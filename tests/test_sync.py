import os
import threading
import time

import pytest

from fake_siyuan import TOKEN, FakeSiYuan
from siyuan_bridge.api import SiYuanAuthError, SiYuanClient, SiYuanUnavailable
from siyuan_bridge.config import Config
from siyuan_bridge.state import State
from siyuan_bridge.syncer import Syncer, is_ignored


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    fake = FakeSiYuan().start()
    folder = tmp_path / "cours"
    folder.mkdir()
    client = SiYuanClient(TOKEN, fake.url)
    nb = client.create_notebook("Cours")
    cfg = Config(token=TOKEN, folder=str(folder), notebook_id=nb["id"], notebook_name="Cours", url=fake.url)
    yield fake, folder, cfg
    fake.stop()


def make_syncer(cfg):
    return Syncer(SiYuanClient(cfg.token, cfg.url), cfg, State.load())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())


def test_import_initial_arborescence(env):
    fake, folder, cfg = env
    write(folder / "algo/cours1.pdf", b"%PDF-1.4 fake")
    write(folder / "algo/notes.md", "---\ntitle: x\n---\n# Bonjour")
    write(folder / "readme.txt", "ligne 1\nligne 2")
    stats = make_syncer(cfg).full_scan()
    assert stats["ajoutés"] == 3
    assert fake.hpaths() == ["/algo", "/algo/cours1.pdf", "/algo/notes", "/readme.txt"]
    assert fake.doc("/algo/notes")["md"] == "# Bonjour"
    pdf_md = fake.doc("/algo/cours1.pdf")["md"]
    assert pdf_md.startswith("[cours1.pdf](assets/cours1-")
    assert len(fake.assets) == 1


def test_anti_doublons_apres_redemarrage(env):
    fake, folder, cfg = env
    write(folder / "a.md", "a")
    make_syncer(cfg).full_scan()
    count = len(fake.docs)
    stats = make_syncer(cfg).full_scan()  # nouvelle instance : l'état est relu depuis le disque
    assert len(fake.docs) == count
    assert sum(stats.values()) == 0


def test_modification_et_suppression(env):
    fake, folder, cfg = env
    write(folder / "d/a.md", "v1")
    s = make_syncer(cfg)
    s.full_scan()
    write(folder / "d/a.md", "version 2")
    s.full_scan()
    assert fake.doc("/d/a")["md"] == "version 2"
    assert fake.hpaths() == ["/d", "/d/a"]
    (folder / "d/a.md").unlink()
    s.full_scan()
    assert fake.hpaths() == ["/d"]
    (folder / "d").rmdir()
    s.full_scan()
    assert fake.hpaths() == []


def test_suppression_dossier_et_enfants(env):
    fake, folder, cfg = env
    write(folder / "x/y/z.md", "z")
    s = make_syncer(cfg)
    s.full_scan()
    assert fake.hpaths() == ["/x", "/x/y", "/x/y/z"]
    import shutil
    shutil.rmtree(folder / "x")
    s.full_scan()
    assert fake.hpaths() == []
    assert s.state.files == {} and s.state.dirs == {}


def test_images_relatives_deviennent_assets(env):
    fake, folder, cfg = env
    write(folder / "img/schema.png", b"\x89PNG fake")
    write(folder / "note.md", "![schéma](img/schema.png) et [web](https://exemple.org)")
    make_syncer(cfg).full_scan()
    md = fake.doc("/note")["md"]
    assert "![schéma](assets/schema-" in md and "https://exemple.org" in md
    assert len(fake.assets) == 1  # l'image n'est téléversée qu'une fois


def test_fichiers_ignores():
    assert is_ignored(".git/config") and is_ignored("a/.hidden.md")
    assert is_ignored("cours.pdf.part") and is_ignored("~$doc.docx") and is_ignored("x.md~")
    assert not is_ignored("a/b.pdf")


def test_file_d_evenements(env):
    fake, folder, cfg = env
    s = make_syncer(cfg)
    s.full_scan()
    write(folder / "nouveau.md", "contenu")
    s.mark(str(folder / "nouveau.md"))
    s.process_dirty(settle=60)       # trop récent : rien
    assert fake.hpaths() == []
    s.process_dirty(settle=0)
    assert fake.hpaths() == ["/nouveau"]
    (folder / "nouveau.md").unlink()
    s.mark(str(folder / "nouveau.md"))
    s.process_dirty(settle=0)
    assert fake.hpaths() == []


def test_carnet_supprime_est_recree(env):
    fake, folder, cfg = env
    write(folder / "a.md", "a")
    s = make_syncer(cfg)
    s.full_scan()
    fake.notebooks.clear()
    fake.docs.clear()
    s.full_scan()
    assert fake.hpaths() == ["/a"] and len(fake.notebooks) == 1


def test_jeton_invalide_et_siyuan_ferme(env):
    fake, folder, cfg = env
    with pytest.raises(SiYuanAuthError):
        SiYuanClient("mauvais", fake.url).list_notebooks()
    assert SiYuanClient("mauvais", fake.url).is_up()
    port = fake.port
    fake.stop()
    client = SiYuanClient(TOKEN, f"http://127.0.0.1:{port}")
    assert not client.is_up()
    with pytest.raises(SiYuanUnavailable):
        client.list_notebooks()
    fake.start(port)  # pour la fermeture propre de la fixture


def test_daemon_temps_reel(env):
    from siyuan_bridge.daemon import run

    fake, folder, cfg = env
    stop = threading.Event()
    thread = threading.Thread(
        target=run, args=(cfg, stop), kwargs=dict(poll_offline=0.2, tick=0.2, settle=0.3), daemon=True)
    thread.start()
    try:
        def wait(cond, timeout=15):
            end = time.time() + timeout
            while time.time() < end:
                if cond():
                    return True
                time.sleep(0.1)
            return False

        write(folder / "live/cours.pdf", b"%PDF live")          # ajout
        assert wait(lambda: "/live/cours.pdf" in fake.hpaths())
        (folder / "live/cours.pdf").rename(folder / "live/renomme.pdf")  # déplacement
        assert wait(lambda: fake.hpaths() == ["/live", "/live/renomme.pdf"])
        os.remove(folder / "live/renomme.pdf")                   # suppression
        assert wait(lambda: fake.hpaths() == ["/live"])
    finally:
        stop.set()
        thread.join(timeout=10)
