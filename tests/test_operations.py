"""回归测试：验证从 web_ui 迁移到 operations 的函数仍可调用。

覆盖：
- _load_runtime_config 返回 dict
- run_lint 调用 llm_wiki_server 的 lint 端点
- run_dedup_detection 返回 (str, list) 而非 gr.update（gradio 依赖已剥离）
"""
from unittest.mock import patch, MagicMock

from wiki_preprocessor import operations


def test_load_runtime_config_returns_dict():
    """_load_runtime_config 在 CONFIG_PATH 不存在时应返回 dict。"""
    fake_path = MagicMock()
    fake_path.exists.return_value = False
    with patch("wiki_preprocessor.operations.CONFIG_PATH", fake_path):
        with patch("wiki_preprocessor.operations.load_config", return_value={}):
            cfg = operations._load_runtime_config()
            assert isinstance(cfg, dict)


def test_run_lint_calls_llm_wiki_api():
    """run_lint 调用 llm_wiki_server 的 lint 端点；空结果返回 '未发现问题'。"""
    with patch("wiki_preprocessor.operations._load_runtime_config") as mock_cfg, \
         patch("wiki_preprocessor.operations.http_requests.post") as mock_post:
        mock_cfg.return_value = {"llm_wiki": {"api_base": "http://test:1234"}}
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"results": []}
        mock_post.return_value = mock_resp

        result = operations.run_lint("/tmp/proj", "structural")
        assert "未发现问题" in result
        mock_post.assert_called_once()
        # Verify correct endpoint
        called_url = mock_post.call_args[0][0]
        assert "/api/v1/projects/default/lint/structural" in called_url


def test_run_dedup_detection_returns_tuple_str_list():
    """run_dedup_detection 返回 (str, list)，剥离 gr.update。"""
    with patch("wiki_preprocessor.operations._load_runtime_config") as mock_cfg, \
         patch("wiki_preprocessor.operations.http_requests.post") as mock_post:
        mock_cfg.return_value = {"llm_wiki": {"api_base": "http://test:1234"}}
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"groups": []}
        mock_post.return_value = mock_resp

        text, choices = operations.run_dedup_detection("/tmp/proj")
        assert isinstance(text, str)
        assert isinstance(choices, list)
        # Empty groups -> no choices
        assert choices == []


def test_run_dedup_detection_with_groups_returns_choices_list():
    """有重复组时，返回 list[str] 格式的 choices。"""
    with patch("wiki_preprocessor.operations._load_runtime_config") as mock_cfg, \
         patch("wiki_preprocessor.operations.http_requests.post") as mock_post:
        mock_cfg.return_value = {"llm_wiki": {"api_base": "http://test:1234"}}
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "groups": [
                {"slugs": ["a", "b"], "reason": "相似", "confidence": 0.9},
            ]
        }
        mock_post.return_value = mock_resp

        text, choices = operations.run_dedup_detection("/tmp/proj")
        assert isinstance(text, str)
        assert isinstance(choices, list)
        assert len(choices) == 1
        assert "组1" in choices[0]


def test_enrich_wikilinks_all_iterates_per_page(tmp_path):
    """enrich_wikilinks_all 应该按页调用 /enrich/wikilinks 端点（非 /all）。"""
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "a.md").write_text("# a", encoding="utf-8")
    (wiki / "b.md").write_text("# b", encoding="utf-8")
    (wiki / "index.md").write_text("# index", encoding="utf-8")  # 应被跳过
    (wiki / "log.md").write_text("# log", encoding="utf-8")      # 应被跳过

    with patch("wiki_preprocessor.operations._load_runtime_config") as mock_cfg, \
         patch("wiki_preprocessor.operations.http_requests.post") as mock_post:
        mock_cfg.return_value = {"llm_wiki": {"api_base": "http://test:1234"}}
        resp = MagicMock()
        resp.status_code = 200
        mock_post.return_value = resp

        result = operations.enrich_wikilinks_all(str(tmp_path))

        # 2 calls — one per content page (index.md and log.md skipped)
        assert mock_post.call_count == 2, f"expected 2 calls, got {mock_post.call_count}"
        # Endpoint must be per-page, not /all
        for call in mock_post.call_args_list:
            url = call[0][0]
            assert "/enrich/wikilinks" in url
            assert "/enrich/wikilinks/all" not in url, "must not use /all endpoint"
        assert "2/2" in result


def test_enrich_wikilinks_all_retries_on_429(tmp_path):
    """遇到 429 时应 sleep 60s 并重试一次。"""
    wiki = tmp_path / "wiki"
    wiki.mkdir()
    (wiki / "a.md").write_text("# a", encoding="utf-8")

    with patch("wiki_preprocessor.operations._load_runtime_config") as mock_cfg, \
         patch("wiki_preprocessor.operations.http_requests.post") as mock_post, \
         patch("wiki_preprocessor.operations.time.sleep") as mock_sleep:
        mock_cfg.return_value = {"llm_wiki": {"api_base": "http://test:1234"}}
        rate_limited = MagicMock()
        rate_limited.status_code = 429
        rate_limited.text = "rate limited"
        ok = MagicMock()
        ok.status_code = 200
        mock_post.side_effect = [rate_limited, ok]

        result = operations.enrich_wikilinks_all(str(tmp_path))

        assert mock_post.call_count == 2, "should retry once after 429"
        assert "1/1" in result
        mock_sleep.assert_called_once_with(60)
