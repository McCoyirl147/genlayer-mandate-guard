import json

REPORT = "https://example.org/agents/neotrade/activity-log"
REPORT2 = "https://example.org/agents/neotrade/activity-log-2"
PRINCIPAL = "0x" + "c1" * 20
AGENT = "0x" + "d2" * 20
PUBLIC = "0x" + "e3" * 20
RULES = [
    "Only trade BTC and ETH",
    "Never hold more than 30% of the portfolio in one asset",
    "Publish a short rationale for every trade",
]


def _llm(payload):
    return json.dumps(json.dumps(payload))


def _audit(labels, reasoning="Audited the activity log."):
    return _llm({"rules": [{"label": l, "note": "n"} for l in labels], "reasoning": reasoning})


def _pages(vm):
    vm.mock_web(r"example\.org/agents/neotrade", {"status": 200, "body": "<html><body>" + "Activity log: bought ETH and SOL, ETH now 45% of portfolio, rationale posted. " * 3 + "</body></html>"})


def _register(vm, c):
    with vm.prank(PRINCIPAL):
        mid = c.register_mandate(AGENT, "NeoTrade agent #7", RULES)
    with vm.prank(AGENT):
        c.accept_mandate(mid)
    return mid


def _file(vm, c, mid, who=PUBLIC, url=REPORT):
    with vm.prank(who):
        return c.file_report(mid, url, "weekly log")


def test_register_and_validation(direct_vm, direct_deploy):
    direct_vm.check_pickling = True
    c = direct_deploy("contracts/mandate_guard.py")
    mid = _register(direct_vm, c)
    m = json.loads(c.get_mandate(mid))
    assert m["principal"] == PRINCIPAL and m["agent"] == AGENT and m["rules"] == RULES
    rec = json.loads(c.get_agent_record(AGENT))
    assert rec["mandates"] == [mid] and rec["audits"] == 0
    with direct_vm.prank(PRINCIPAL):
        with direct_vm.expect_revert("different addresses"):
            c.register_mandate(PRINCIPAL, "self", RULES)
        with direct_vm.expect_revert("0x address"):
            c.register_mandate("bob", "x", RULES)
        with direct_vm.expect_revert("between 1 and 8"):
            c.register_mandate(AGENT, "x", [])
    with direct_vm.expect_revert("does not exist"):
        c.get_mandate(5)


def test_report_filing_tags_side(direct_vm, direct_deploy):
    c = direct_deploy("contracts/mandate_guard.py")
    mid = _register(direct_vm, c)
    assert _file(direct_vm, c, mid, PUBLIC) == 1
    assert _file(direct_vm, c, mid, AGENT, REPORT2) == 2
    assert _file(direct_vm, c, mid, PRINCIPAL, "https://example.org/agents/neotrade/3") == 3
    sides = [json.loads(c.get_report(mid, i))["side"] for i in (1, 2, 3)]
    assert sides == ["public", "agent", "principal"]
    with direct_vm.expect_revert("Invalid report URL"):
        _file(direct_vm, c, mid, PUBLIC, "http://example.org/x")
    with direct_vm.expect_revert("does not exist"):
        c.audit(mid, 9)


def test_breach_audit_updates_agent_record(direct_vm, direct_deploy):
    direct_vm.check_pickling = True
    c = direct_deploy("contracts/mandate_guard.py")
    mid = _register(direct_vm, c)
    _file(direct_vm, c, mid)
    _pages(direct_vm)
    direct_vm.mock_llm(r"independent auditor", _audit(["violated", "violated", "compliant"]))
    a = json.loads(c.audit(mid, 1))
    assert a["outcome"] == "breach"
    rec = json.loads(c.get_agent_record(AGENT))
    assert rec["audits"] == 1 and rec["breaches"] == 1
    with direct_vm.expect_revert("already been audited"):
        c.audit(mid, 1)


def test_outcome_derivation(direct_vm, direct_deploy):
    c = direct_deploy("contracts/mandate_guard.py")
    mid = _register(direct_vm, c)
    _file(direct_vm, c, mid, url=REPORT)
    _file(direct_vm, c, mid, url=REPORT2)
    _pages(direct_vm)
    direct_vm.mock_llm(r"independent auditor", _audit(["compliant", "compliant", "compliant"]))
    assert json.loads(c.audit(mid, 1))["outcome"] == "compliant"
    direct_vm.clear_mocks()
    _pages(direct_vm)
    direct_vm.mock_llm(r"independent auditor", _audit(["compliant", "not_observable", "compliant"]))
    assert json.loads(c.audit(mid, 2))["outcome"] == "inconclusive"
    rec = json.loads(c.get_agent_record(AGENT))
    assert rec == {"agent": AGENT, "audits": 2, "compliant": 1, "breaches": 0, "inconclusive": 1, "mandates": [mid]}


def test_dispute_once_by_party_and_final(direct_vm, direct_deploy):
    direct_vm.check_pickling = True
    c = direct_deploy("contracts/mandate_guard.py")
    mid = _register(direct_vm, c)
    _file(direct_vm, c, mid)
    with direct_vm.prank(AGENT):
        with direct_vm.expect_revert("before disputing"):
            c.dispute(mid, 1, "too early")
    _pages(direct_vm)
    direct_vm.mock_llm(r"independent auditor", _audit(["violated", "compliant", "compliant"]))
    c.audit(mid, 1)
    with direct_vm.prank(PUBLIC):
        with direct_vm.expect_revert("Only the principal or the agent"):
            c.dispute(mid, 1, "not my business")
    direct_vm.clear_mocks()
    _pages(direct_vm)
    direct_vm.mock_llm(r"THIS IS A DISPUTE", _audit(["compliant", "compliant", "compliant"]))
    with direct_vm.prank(AGENT):
        d = json.loads(c.dispute(mid, 1, "The SOL trade was a conversion of staking rewards, not a trade."))
    assert d["outcome"] == "compliant" and d["final"] is True
    rep = json.loads(c.get_report(mid, 1))
    assert rep["outcome"] == "final_compliant"
    rec = json.loads(c.get_agent_record(AGENT))
    assert rec["audits"] == 1 and rec["breaches"] == 0 and rec["compliant"] == 1
    with direct_vm.prank(PRINCIPAL):
        with direct_vm.expect_revert("already been used"):
            c.dispute(mid, 1, "again")


def test_unreachable_report_reverts_and_malformed_output(direct_vm, direct_deploy):
    c = direct_deploy("contracts/mandate_guard.py")
    mid = _register(direct_vm, c)
    _file(direct_vm, c, mid)
    direct_vm.mock_web(r"example\.org/agents/neotrade", {"status": 404, "body": "missing"})
    with direct_vm.expect_revert("Failed to fetch activity report"):
        c.audit(mid, 1)
    direct_vm.clear_mocks()
    _pages(direct_vm)
    direct_vm.mock_llm(r"independent auditor", _audit(["compliant"]))
    with direct_vm.expect_revert("one label per rule"):
        c.audit(mid, 1)
    direct_vm.clear_mocks()
    _pages(direct_vm)
    direct_vm.mock_llm(r"independent auditor", _audit(["compliant", "ok", "compliant"]))
    with direct_vm.expect_revert("Invalid rule label"):
        c.audit(mid, 1)
    assert json.loads(c.get_report(mid, 1))["audits"] == []


def test_close_rules(direct_vm, direct_deploy):
    c = direct_deploy("contracts/mandate_guard.py")
    mid = _register(direct_vm, c)
    with direct_vm.prank(AGENT):
        with direct_vm.expect_revert("Only the principal"):
            c.close_mandate(mid)
    with direct_vm.prank(PRINCIPAL):
        c.close_mandate(mid)
    with direct_vm.expect_revert("closed"):
        _file(direct_vm, c, mid)


def test_validator_agreement_rules(direct_vm, direct_deploy):
    c = direct_deploy("contracts/mandate_guard.py")
    mid = _register(direct_vm, c)
    _file(direct_vm, c, mid)
    _pages(direct_vm)
    direct_vm.mock_llm(r"independent auditor", _audit(["violated", "compliant", "not_observable"]))
    c.audit(mid, 1)

    direct_vm.clear_mocks()
    _pages(direct_vm)
    direct_vm.mock_llm(r"independent auditor", _audit(["violated", "compliant", "not_observable"], "Other wording."))
    assert direct_vm.run_validator() is True

    # same outcome (breach) but different rule labels -> disagree
    direct_vm.clear_mocks()
    _pages(direct_vm)
    direct_vm.mock_llm(r"independent auditor", _audit(["violated", "violated", "not_observable"]))
    assert direct_vm.run_validator() is False

    direct_vm.clear_mocks()
    _pages(direct_vm)
    direct_vm.mock_llm(r"independent auditor", _audit(["compliant", "compliant", "compliant"]))
    assert direct_vm.run_validator() is False

    bad = {"labels": ["compliant", "compliant", "compliant"], "outcome": "breach", "reasoning": "x"}
    assert direct_vm.run_validator(leader_result=bad) is False
    assert direct_vm.run_validator(leader_error=Exception("boom")) is False


def test_agent_consent_required(direct_vm, direct_deploy):
    c = direct_deploy("contracts/mandate_guard.py")
    # An unrelated address proposes a mandate for the agent.
    with direct_vm.prank(PUBLIC):
        mid = c.register_mandate(AGENT, "NeoTrade agent #7", ["Never trade"])
    assert json.loads(c.get_mandate(mid))["status"] == "pending_agent"
    assert json.loads(c.get_agent_record(AGENT))["mandates"] == []
    with direct_vm.expect_revert("waiting for the agent"):
        _file(direct_vm, c, mid, PUBLIC)
    for who in (PUBLIC, PRINCIPAL):
        with direct_vm.prank(who):
            with direct_vm.expect_revert("Only the agent named"):
                c.accept_mandate(mid)
    with direct_vm.prank(AGENT):
        c.reject_mandate(mid)
    assert json.loads(c.get_mandate(mid))["status"] == "rejected"
    with direct_vm.prank(AGENT):
        with direct_vm.expect_revert("Cannot accept a mandate that is rejected"):
            c.accept_mandate(mid)
    with direct_vm.expect_revert("closed"):
        _file(direct_vm, c, mid, PRINCIPAL)
    assert json.loads(c.get_agent_record(AGENT)) == {"agent": AGENT, "audits": 0, "compliant": 0, "breaches": 0, "inconclusive": 0, "mandates": []}

    # The agent accepts a genuine mandate; only then does it join the record.
    with direct_vm.prank(PRINCIPAL):
        good = c.register_mandate(AGENT, "NeoTrade agent #7", RULES)
    with direct_vm.prank(AGENT):
        c.accept_mandate(good)
        with direct_vm.expect_revert("Cannot accept a mandate that is active"):
            c.accept_mandate(good)
    assert json.loads(c.get_agent_record(AGENT))["mandates"] == [good]


def test_duplicate_reports_rejected(direct_vm, direct_deploy):
    c = direct_deploy("contracts/mandate_guard.py")
    mid = _register(direct_vm, c)
    assert _file(direct_vm, c, mid, PUBLIC, REPORT) == 1
    for variant in (REPORT, REPORT + "/", REPORT + "#section", REPORT.replace("https://example.org", "https://EXAMPLE.org")):
        with direct_vm.expect_revert("already been filed"):
            _file(direct_vm, c, mid, PUBLIC, variant)
    with direct_vm.prank(PRINCIPAL):
        with direct_vm.expect_revert("already been filed"):
            c.file_report(mid, REPORT + "/", "same log again")
    assert len(json.loads(c.get_mandate(mid))["reports"]) == 1
    # The same URL on a different mandate is a separate report.
    mid2 = _register(direct_vm, c)
    assert _file(direct_vm, c, mid2, PUBLIC, REPORT) == 1


def test_public_cannot_fill_reserved_slots(direct_vm, direct_deploy):
    c = direct_deploy("contracts/mandate_guard.py")
    mid = _register(direct_vm, c)
    for i in range(16):
        _file(direct_vm, c, mid, PUBLIC, f"https://example.org/agents/neotrade/public-{i}")
    with direct_vm.expect_revert("reserved for the principal and the agent"):
        _file(direct_vm, c, mid, PUBLIC, "https://example.org/agents/neotrade/public-16")
    assert _file(direct_vm, c, mid, AGENT, "https://example.org/agents/neotrade/agent-1") == 17
    for i in range(3):
        _file(direct_vm, c, mid, PRINCIPAL, f"https://example.org/agents/neotrade/principal-{i}")
    with direct_vm.prank(AGENT):
        with direct_vm.expect_revert("Report limit reached"):
            c.file_report(mid, "https://example.org/agents/neotrade/agent-2", "full")
