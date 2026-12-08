import pytest

from clipper_mcp import creators


def test_template_copied_and_upsert(clipper_home):
    assert any(c["handle"] == "examplestreamer" for c in creators.list_creators())
    creators.upsert_creator("CoolStreamer", permission_status="clipping_program",
                            platforms={"twitch": "coolstreamer"}, credit="@coolstreamer")
    assert creators.find_creator("coolstreamer", "twitch")["permission_status"] == "clipping_program"
    assert creators.find_creator("@CoolStreamer")["credit"] == "@coolstreamer"
    creators.upsert_creator("coolstreamer", notes="pays per 1k views")
    c = creators.find_creator("coolstreamer")
    assert c["notes"] == "pays per 1k views" and c["permission_status"] == "clipping_program"


def test_invalid_status_and_report():
    with pytest.raises(ValueError):
        creators.upsert_creator("x", permission_status="maybe")
    r = creators.permission_report("nobody", "youtube")
    assert r["in_allowlist"] is False and r["permission_status"] == "unknown"
