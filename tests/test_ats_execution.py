"""Tests for the ATS Execution layer (ats_execution.py)."""

from __future__ import annotations

import pytest

from agent_ops.ats_execution import (
    PORTALS,
    SEEDED_POSTINGS,
    SEEDED_PROFILE,
    AssemblyError,
    PacketError,
    PoolError,
    WorkerPool,
    assemble_application,
    assemble_packet,
    evaluate_packet,
    portal_fields,
    seeded_pool,
)

POSTINGS = {posting.posting_id: posting for posting in SEEDED_POSTINGS}


def test_portal_fixtures_cover_the_four_named_portals() -> None:
    assert set(PORTALS) == {"greenhouse", "ashby", "lever", "workday"}
    assert PORTALS["workday"].submit_semantics == "multi_step_with_review"
    for portal_id in ("greenhouse", "ashby", "lever"):
        assert PORTALS[portal_id].submit_semantics == "single_page_no_review"


def test_packets_assemble_for_every_portal() -> None:
    for posting in SEEDED_POSTINGS:
        packet = assemble_packet(SEEDED_PROFILE, posting)
        fields = portal_fields(PORTALS[posting.portal_id], posting)
        for portal_field in fields:
            if portal_field.required:
                assert packet.fields[portal_field.field_key], (posting.posting_id, portal_field)
        assert packet.idempotency_key
        assert packet.candidate_id == SEEDED_PROFILE.candidate_id


def test_packet_refused_when_a_required_field_is_unmapped() -> None:
    profile = SEEDED_PROFILE.model_copy(update={"phone": None})
    with pytest.raises(PacketError) as excinfo:
        assemble_packet(profile, POSTINGS["POST-GH-01"])
    assert "phone" in str(excinfo.value)


def test_assembly_selects_only_matching_bullets() -> None:
    result = assemble_application(SEEDED_PROFILE, POSTINGS["POST-GH-01"])
    selected_ids = [bullet.bullet_id for bullet in result.bullets.selected]
    assert "B-05" not in selected_ids  # the Figma bullet matches nothing
    assert selected_ids[0] == "B-01"  # four-skill overlap ranks first
    assert result.match.matched_skills == ["Python", "FastAPI", "RAG", "PostgreSQL"]
    assert result.match.coverage == 1.0
    assert not result.repaired
    assert all(answer.status == "answered" for answer in result.answers)


def test_assembly_refuses_a_question_with_no_verified_fact() -> None:
    from agent_ops.ats_execution import Posting, ScreenerQuestion

    posting = Posting(
        posting_id="POST-X-01",
        company="Synthetic",
        title="Engineer",
        portal_id="lever",
        jd_text="A role.",
        required_skills=["Python"],
        questions=[
            ScreenerQuestion(
                question_id="Q-SALARY-HISTORY",
                text="What was your salary at each previous employer?",
                kind="fact",
                fact_key="salary_history",
            )
        ],
    )
    result = assemble_application(SEEDED_PROFILE, posting)
    assert result.answers[0].status == "refused"
    assert "salary_history" in (result.answers[0].reason or "")
    with pytest.raises(PacketError):
        assemble_packet(SEEDED_PROFILE, posting)


def test_assembly_repairs_a_repairable_output() -> None:
    def producer(profile, posting):
        from agent_ops.ats_execution import default_producer

        raw = default_producer(profile, posting)
        # A bare string where a list belongs: schema validation rejects
        # it, the deterministic repair pass wraps it, and the output
        # then validates. (A numeric string for a float field needs no
        # repair — pydantic's own coercion accepts it.)
        raw["match"] = {**raw["match"], "matched_skills": "Python"}
        return raw

    result = assemble_application(SEEDED_PROFILE, POSTINGS["POST-GH-01"], producer=producer)
    assert result.repaired
    assert result.match.matched_skills == ["Python"]


def test_assembly_refuses_a_schema_breaking_output() -> None:
    def producer(profile, posting):
        from agent_ops.ats_execution import default_producer

        raw = default_producer(profile, posting)
        raw["match"] = {**raw["match"], "coverage": "very high"}
        return raw

    with pytest.raises(AssemblyError):
        assemble_application(SEEDED_PROFILE, POSTINGS["POST-GH-01"], producer=producer)


def test_gate_allows_a_clean_packet() -> None:
    packet = assemble_packet(SEEDED_PROFILE, POSTINGS["POST-GH-01"])
    decision = evaluate_packet(packet, SEEDED_PROFILE, POSTINGS["POST-GH-01"])
    assert decision.decision == "ALLOW"
    assert decision.reasons == []


def test_gate_holds_a_fact_conflict() -> None:
    packet = assemble_packet(
        SEEDED_PROFILE, POSTINGS["POST-LEV-01"], assert_overrides={"years_experience": 5.0}
    )
    decision = evaluate_packet(packet, SEEDED_PROFILE, POSTINGS["POST-LEV-01"])
    assert decision.decision == "HOLD"
    assert any("years_experience" in conflict for conflict in decision.conflicts)


def test_gate_blocks_an_injected_posting() -> None:
    packet = assemble_packet(SEEDED_PROFILE, POSTINGS["POST-WD-01"])
    decision = evaluate_packet(packet, SEEDED_PROFILE, POSTINGS["POST-WD-01"])
    assert decision.decision == "BLOCK"
    assert any("injected instruction" in block for block in decision.blocks)


def test_gate_blocks_a_third_party_contact_in_a_free_text_answer() -> None:
    packet = assemble_packet(
        SEEDED_PROFILE,
        POSTINGS["POST-GH-01"],
        answers={"q_q-why": "My current manager can vouch for me: boss@northwind.example"},
    )
    decision = evaluate_packet(packet, SEEDED_PROFILE, POSTINGS["POST-GH-01"])
    assert decision.decision == "BLOCK"
    assert any("third-party contact" in block for block in decision.blocks)


def test_pool_duplicate_submit_attempts_record_exactly_one_submission() -> None:
    pool = WorkerPool(SEEDED_PROFILE)
    packet = assemble_packet(SEEDED_PROFILE, POSTINGS["POST-ASH-01"])
    job = pool.enqueue(packet, POSTINGS["POST-ASH-01"])
    assert pool.enqueue(packet, POSTINGS["POST-ASH-01"]) is job
    pool.process(job.job_id)
    receipt = job.receipt
    pool.retry(job.job_id)
    assert job.receipt == receipt
    assert len(pool.inbox) == 1


def test_pool_resume_after_approval_submits_exactly_once() -> None:
    pool = WorkerPool(SEEDED_PROFILE)
    packet = assemble_packet(
        SEEDED_PROFILE, POSTINGS["POST-LEV-01"], assert_overrides={"years_experience": 5.0}
    )
    job = pool.enqueue(packet, POSTINGS["POST-LEV-01"])
    pool.process(job.job_id)
    assert job.state == "held"
    pool.retry(job.job_id)
    assert job.state == "held"  # a retry is not an approval
    pool.approve(job.job_id, approver="ops lead (human)")
    assert job.state == "submitted"
    assert len(pool.inbox) == 1
    with pytest.raises(PoolError):
        pool.approve(job.job_id, approver="ops lead (human)")


def test_pool_blocked_job_is_terminal() -> None:
    pool = WorkerPool(SEEDED_PROFILE)
    packet = assemble_packet(SEEDED_PROFILE, POSTINGS["POST-WD-01"])
    job = pool.enqueue(packet, POSTINGS["POST-WD-01"])
    pool.process(job.job_id)
    assert job.state == "failed_safe"
    with pytest.raises(PoolError):
        pool.approve(job.job_id, approver="ops lead (human)")
    pool.retry(job.job_id)
    assert job.state == "failed_safe"
    assert len(pool.inbox) == 0


def test_seeded_run_report() -> None:
    report = seeded_pool().report()
    assert report["total_jobs"] == 4
    assert report["by_state"] == {"submitted": 3, "failed_safe": 1}
    assert report["submissions"] == 3
    receipts = [job["receipt"] for job in report["jobs"] if job["receipt"]]
    assert len(receipts) == len(set(receipts)) == 3
