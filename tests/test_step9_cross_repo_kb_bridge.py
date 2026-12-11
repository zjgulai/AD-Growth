import asyncio
import json
from pathlib import Path
import pytest
from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.ingestors import load_seed_csv
from ad_growth.kb_bridge import (
    check_ad_agent_bridge_status,
    propose_knowledge_card_to_staging,
    resolve_ad_agent_bridge,
)
from ad_growth.storage import AdGrowthStore


def _create_mock_ad_agent_repo(root: Path, audit_exit_code: int = 0) -> Path:
    repo = root / "AD-Agent"
    (repo / "src").mkdir(parents=True, exist_ok=True)
    (repo / "staging").mkdir(parents=True, exist_ok=True)
    mock_audit = f"""import sys
print("AD-Agent kb_audit.py executed successfully (9-field + ontology gate OK)")
sys.exit({audit_exit_code})
"""
    (repo / "src" / "kb_audit.py").write_text(mock_audit, encoding="utf-8")
    return repo


def test_cross_repo_delivery_runs_external_kb_audit_and_is_idempotent(tmp_path: Path):
    mock_repo = _create_mock_ad_agent_repo(tmp_path, audit_exit_code=0)
    store = AdGrowthStore(db_path=str(tmp_path / "bridge.duckdb"))
    clf = HighThroughputAdClassifier()
    clf.client = None
    rows, tel = asyncio.run(clf.classify_batch(load_seed_csv()))
    store.save_batch(rows, tel, replace=True)

    status = check_ad_agent_bridge_status(target_repo_path=str(mock_repo))
    assert status["connected"] is True
    assert status["kb_audit_available"] is True

    # 1. Dry-run previews without writing files
    dry = propose_knowledge_card_to_staging(
        store=store, competitor="Eufy", target_repo_path=str(mock_repo), dry_run=True
    )
    assert dry["status"] == "dry_run_preview"
    assert dry["kb_audit_passed"] is True
    assert not Path(dry["planned_markdown_path"]).exists()

    # 2. Live cross-repo delivery writes .md + .graph.json + .manifest.json & runs kb_audit.py
    res = propose_knowledge_card_to_staging(
        store=store, competitor="Eufy", target_repo_path=str(mock_repo), run_audit=True
    )
    assert res["status"] == "staged_for_human_review"
    assert res["ad_agent_connected"] is True
    assert res["kb_audit_passed"] is True
    assert res["external_kb_audit"]["executed"] is True
    assert res["external_kb_audit"]["passed"] is True
    assert "AD-Agent kb_audit.py executed successfully" in res["external_kb_audit"]["stdout"]

    md_file = Path(res["staging_markdown_path"])
    assert md_file.exists()
    assert mock_repo in md_file.parents
    assert Path(res["staging_ontology_path"]).exists()
    assert Path(res["staging_manifest_path"]).exists()

    # 3. Second delivery with identical content hits idempotency lock
    res_again = propose_knowledge_card_to_staging(
        store=store, competitor="Eufy", target_repo_path=str(mock_repo), run_audit=True
    )
    assert res_again["status"] == "idempotent_hit"


def test_security_guardrail_blocks_writing_to_main_cards_or_traversal(tmp_path: Path):
    mock_repo = _create_mock_ad_agent_repo(tmp_path)
    with pytest.raises(ValueError, match="cards/"):
        resolve_ad_agent_bridge(
            target_repo_path=str(mock_repo),
            staging_subdir="docs/knowledge/ad-agent-qa/cards",
        )
    with pytest.raises(ValueError, match="traversal"):
        resolve_ad_agent_bridge(
            target_repo_path=str(mock_repo),
            staging_subdir="staging/../../cards",
        )


def test_failing_external_kb_audit_surfaces_failure_verdict(tmp_path: Path):
    mock_repo = _create_mock_ad_agent_repo(tmp_path, audit_exit_code=1)
    store = AdGrowthStore(db_path=str(tmp_path / "bridge_fail.duckdb"))
    clf = HighThroughputAdClassifier()
    clf.client = None
    rows, tel = asyncio.run(clf.classify_batch(load_seed_csv()))
    store.save_batch(rows, tel, replace=True)

    res = propose_knowledge_card_to_staging(
        store=store, competitor="Elvie", target_repo_path=str(mock_repo), run_audit=True
    )
    assert res["local_precheck"]["passed"] is True
    assert res["external_kb_audit"]["executed"] is True
    assert res["external_kb_audit"]["passed"] is False
    assert res["kb_audit_passed"] is False


def test_mcp_cross_repo_bridge_tools(tmp_path: Path):
    from mcp_server import check_ad_agent_bridge_status as mcp_bridge_status
    from mcp_server import propose_winning_card_to_ad_agent_staging

    mock_repo = _create_mock_ad_agent_repo(tmp_path, audit_exit_code=0)
    st = json.loads(mcp_bridge_status(target_repo_path=str(mock_repo)))
    assert st["connected"] is True

    staged = json.loads(
        propose_winning_card_to_ad_agent_staging(
            competitor="Medela", target_repo_path=str(mock_repo), run_audit=True
        )
    )
    assert staged["ad_agent_connected"] is True
    assert staged["external_kb_audit"]["passed"] is True
