from app.api.kyc import _verification_passed


def test_all_required_checks_pass():
    payload = {
        "verification_status": "Completed",
        "status": True,
        "data": {
            "id": {"status": True},
            "selfie": {"status": True},
        },
    }
    assert _verification_passed(payload) is True


def test_identity_failure():
    payload = {
        "verification_status": "Completed",
        "status": True,
        "data": {
            "id": {"status": False},
            "selfie": {"status": True},
        },
    }
    assert _verification_passed(payload) is False


def test_liveness_failure():
    payload = {
        "verification_status": "Completed",
        "status": True,
        "data": {
            "id": {"status": True},
            "selfie": {"status": False},
        },
    }
    assert _verification_passed(payload) is False


def test_incomplete_verification():
    payload = {
        "verification_status": "Ongoing",
        "status": True,
        "data": {
            "id": {"status": True},
            "selfie": {"status": True},
        },
    }
    assert _verification_passed(payload) is False


def test_aml_failure():
    payload = {
        "verification_status": "Completed",
        "status": True,
        "data": {
            "id": {"status": True},
            "selfie": {"status": True},
        },
        "aml": {"status": False},
    }
    assert _verification_passed(payload) is False
