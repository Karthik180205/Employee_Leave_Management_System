from fastapi.testclient import TestClient

from backend.tests.conftest import login


def test_login_returns_role_and_invalid_password_is_denied(client: TestClient) -> None:
    response = client.post(
        "/api/login",
        json={"email": "employee.one@example.com", "password": "EmployeeOne123!"},
    )
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "EMPLOYEE"
    assert "access_token" not in response.json()
    assert "leave_session" in response.headers["set-cookie"]
    assert "httponly" in response.headers["set-cookie"].lower()

    invalid = client.post(
        "/api/login",
        json={"email": "employee.one@example.com", "password": "wrong"},
    )
    assert invalid.status_code == 401
    assert invalid.json()["detail"] == "Invalid email or password."


def test_valid_login_replaces_an_old_session_but_bad_password_does_not(
    client: TestClient,
) -> None:
    first_login = client.post(
        "/api/login",
        json={"email": "employee.one@example.com", "password": "EmployeeOne123!"},
    )
    assert first_login.status_code == 200
    old_cookie = client.cookies.get("leave_session")
    assert old_cookie
    client.cookies.clear()

    invalid = client.post(
        "/api/login",
        json={"email": "employee.one@example.com", "password": "wrong"},
    )
    assert invalid.status_code == 401
    assert client.get(
        "/api/me",
        headers={"Cookie": f"leave_session={old_cookie}"},
    ).status_code == 200

    replacement = client.post(
        "/api/login",
        json={"email": "employee.one@example.com", "password": "EmployeeOne123!"},
    )
    assert replacement.status_code == 200
    new_cookie = client.cookies.get("leave_session")
    assert new_cookie and new_cookie != old_cookie
    assert client.get(
        "/api/me",
        headers={"Cookie": f"leave_session={old_cookie}"},
    ).status_code == 401
    assert client.get("/api/me").status_code == 200


def test_employee_and_manager_routes_enforce_roles(client: TestClient) -> None:
    employee_headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    manager_headers = login(client, "manager.one@example.com", "ManagerOne123!")

    assert client.get("/api/leave-balance", headers=employee_headers).status_code == 200
    assert client.get("/api/leaves/team", headers=employee_headers).status_code == 403
    assert client.get("/api/leave-balance", headers=manager_headers).status_code == 403
    assert client.get("/api/leaves/team", headers=manager_headers).status_code == 200
    assert client.get(
        "/api/me",
        headers={"Cookie": "leave_session=not-a-valid-token"},
    ).status_code == 401


def test_change_password_validates_and_revokes_current_session(
    client: TestClient,
) -> None:
    headers = login(client, "employee.one@example.com", "EmployeeOne123!")

    incorrect = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={
            "current_password": "wrong",
            "new_password": "EmployeeNew123!",
        },
    )
    assert incorrect.status_code == 400
    assert incorrect.json()["detail"] == "Current password is incorrect."

    unchanged = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={
            "current_password": "EmployeeOne123!",
            "new_password": "EmployeeOne123!",
        },
    )
    assert unchanged.status_code == 400

    changed = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={
            "current_password": "EmployeeOne123!",
            "new_password": "EmployeeNew123!",
        },
    )
    assert changed.status_code == 204
    assert client.get("/api/me").status_code == 401
    assert client.post(
        "/api/login",
        json={"email": "employee.one@example.com", "password": "EmployeeOne123!"},
    ).status_code == 401
    assert client.post(
        "/api/login",
        json={"email": "employee.one@example.com", "password": "EmployeeNew123!"},
    ).status_code == 200


def test_logout_revokes_session_and_allows_sign_in_again(client: TestClient) -> None:
    headers = login(client, "employee.one@example.com", "EmployeeOne123!")
    signed_out = client.post("/api/logout", headers=headers)
    assert signed_out.status_code == 204
    assert client.get("/api/me").status_code == 401
    signed_in = client.post(
        "/api/login",
        json={"email": "employee.one@example.com", "password": "EmployeeOne123!"},
    )
    assert signed_in.status_code == 200
