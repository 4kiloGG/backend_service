from security.authz import UserContext


def test_user_context_supports_attribute_and_dict_access():
    user = UserContext(user_id="u1", role="admin")
    assert user.user_id == "u1" and user.id == "u1"
    assert user["id"] == "u1" and user["user_id"] == "u1" and user["role"] == "admin"
    assert user.get("role") == "admin"
    assert user.get("email") is None
