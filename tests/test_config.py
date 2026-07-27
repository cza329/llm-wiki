import pytest
from pathlib import Path
import yaml
from wiki_preprocessor.config import load_config


def test_load_config_from_file(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text(yaml.dump({
        "vlm": {
            "model": "glm-5v-turbo",
            "api_base": "https://open.bigmodel.cn/api/paas/v4",
            "api_key": "test-key",
            "prompt": "Describe this image.",
        },
        "asr": {
            "use_gpu": True,
        },
        "preprocessing": {
            "output_dir": "./preprocessed",
        },
    }))
    config = load_config(config_file)
    assert config["vlm"]["model"] == "glm-5v-turbo"
    assert config["asr"]["use_gpu"] is True


def test_load_config_defaults(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("vlm:\n  api_key: test-key\n")
    config = load_config(config_file)
    assert config["vlm"]["model"] == "qwen3.5-plus"
    assert config["vlm"]["api_base"] == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert config["asr"]["use_gpu"] is True


def test_load_config_missing_file():
    with pytest.raises(FileNotFoundError):
        load_config(Path("/nonexistent/config.yaml"))
