"""Starter presets appear once, can be deleted, and stay deleted."""
import os, sys, pathlib, tempfile
sys.dont_write_bytecode = True
SRC = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC / "core")]
os.environ["WE_SETTINGS_PATH"] = str(pathlib.Path(tempfile.mkdtemp(prefix="we_dp_")) / "settings.json")
import we_settings
we_settings.seed_default_presets()
p = we_settings.get_presets()
assert {"1080p", "1440p", "Ultrawide 1440p"} <= set(p), p
assert p["Ultrawide 1440p"]["w"] == "3440" and p["1080p"]["res"] == "1920 x 1080" and p["1440p"]["mode"] == "res"
we_settings.delete_presets(["1440p"])
we_settings.seed_default_presets()
assert "1440p" not in we_settings.get_presets()          # deleted stays deleted
print("OK default presets")
