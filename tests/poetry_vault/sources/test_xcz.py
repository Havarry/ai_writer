"""xcz.py 单元测试。"""
import pytest
import json
from scripts.poetry_vault.sources.xcz import (
    slugify_chinese,
    make_markdown,
    _dynasty_folder_for_collection,
    COLLECTIONS,
)


SAMPLE_WORK = {
    "authorName": "张九龄",
    "ACL": {"_owner": {"write": True}, "*": {"read": True}},
    "dynasty": "唐",
    "layout": "center",
    "content": "江南有丹橘，经冬犹绿林。\r\n岂伊地气暖？自有岁寒心。\r\n可以荐嘉客，奈何阻重深。",
    "workId": 10464,
    "title": "感遇（其七）",
    "objectId": "57b93ccf165abd0054c1cc44",
    "createdAt": "2016-08-21T05:31:59.727Z",
    "updatedAt": "2026-08-17T15:37:04.258Z",
    "__type": "Object",
    "className": "Work",
}


def test_slugify_chinese_basic():
    assert slugify_chinese("寒食") == "寒食"
    assert slugify_chinese("感遇（其七）") == "感遇（其七）"
    assert slugify_chinese("") == "untitled"


def test_slugify_chinese_removes_invalid():
    assert "/" not in slugify_chinese("a/b")
    assert ":" not in slugify_chinese("a:b")


def test_make_markdown_includes_all_lc_fields():
    """用户要求：接口字段全部采集回来。"""
    md = make_markdown(SAMPLE_WORK, collection_name="唐诗三百首")
    # 标准字段
    assert "title: 感遇（其七）" in md
    assert 'author: "[[张九龄]]"' in md
    assert "dynasty: 唐" in md
    # LeanCloud 原始字段
    assert "xcz_work_id: 10464" in md
    assert 'xcz_object_id: "57b93ccf165abd0054c1cc44"' in md
    assert 'xcz_layout: "center"' in md
    assert 'xcz_created_at: "2016-08-21T05:31:59.727Z"' in md
    assert 'xcz_updated_at: "2026-08-17T15:37:04.258Z"' in md
    assert "xcz_acl:" in md
    assert 'xcz_collection: "唐诗三百首"' in md


def test_make_markdown_content_crlf_normalized():
    """API 返回 content 含 \\r\\n，需要清洗为 \\n。"""
    md = make_markdown(SAMPLE_WORK)
    assert "\\r\\n" not in md
    assert "江南有丹橘" in md
    assert "岂伊地气暖" in md
    # 应该是换行而非裸 \r
    assert "\r" not in md


def test_make_markdown_id_uses_object_id():
    md = make_markdown(SAMPLE_WORK)
    assert "id: xcz-57b93ccf165abd0054c1cc44" in md


def test_make_markdown_dynasty_normalization():
    work = dict(SAMPLE_WORK, dynasty="唐")
    md = make_markdown(work)
    assert "dynasty: 唐" in md

    work5 = dict(SAMPLE_WORK, dynasty="五代十国")
    md5 = make_markdown(work5)
    assert "dynasty: 五代" in md5


def test_make_markdown_collection_name_in_body():
    md = make_markdown(SAMPLE_WORK, collection_name="唐诗三百首")
    assert "选本《唐诗三百首》" in md
    assert "xcz_collection: \"唐诗三百首\"" in md


def test_make_markdown_sources_includes_workid():
    md = make_markdown(SAMPLE_WORK)
    assert "workId: 10464" in md
    assert "objectId:" in md
    # avoscloud.com 在 sources 里是合理的（API endpoint）— 不强制
    assert "xcz.im" in md  # 主源信息保留
    assert "LeanCloud" in md  # API 真实


def test_dynasty_folder_for_collection():
    assert _dynasty_folder_for_collection("唐诗三百首", []) == "唐诗"
    assert _dynasty_folder_for_collection("宋诗精选", []) == "宋诗"
    assert _dynasty_folder_for_collection("诗经全集", []) == "历代诗"
    assert _dynasty_folder_for_collection("楚辞全集", []) == "历代诗"
    assert _dynasty_folder_for_collection("千家诗", []) == "蒙学"
    assert _dynasty_folder_for_collection("声律启蒙", []) == "蒙学"
    assert _dynasty_folder_for_collection("幼学琼林", []) == "蒙学"
    assert _dynasty_folder_for_collection("白香词谱", []) == "词"


def test_collections_have_required_fields():
    for c in COLLECTIONS:
        assert "id" in c
        assert "name" in c
        assert len(c["id"]) >= 20  # MongoDB ObjectId length


def test_make_markdown_handles_missing_optional_fields():
    """最少字段 work（无 ACL/createdAt）。"""
    minimal = {
        "authorName": "李白",
        "dynasty": "唐",
        "content": "床前明月光\r\n疑是地上霜",
        "title": "静夜思",
        "workId": 1,
        "objectId": "abc",
    }
    md = make_markdown(minimal)
    assert "title: 静夜思" in md
    assert 'xcz_object_id: "abc"' in md
    # 不应有 None 或空
    assert "None" not in md
