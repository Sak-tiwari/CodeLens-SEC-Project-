"""Password login: wrong passwords are refused, roles come from the session not from headers."""
import unittest

from backend import auth, services
from backend.app import create_app

TEACHER, STUDENT = "Teacher@0123", "Student@0123"


class TestLogin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        services.seed(reset=True)
        cls.c = create_app(seed_if_empty=False, require_login=True).test_client()
        cls.student = cls.c.get("/api/login/students").get_json()[0]

    @classmethod
    def tearDownClass(cls):
        create_app(seed_if_empty=False, require_login=False)   # leave the shared app open for other test modules

    def setUp(self):
        auth.reset()

    def login(self, role, password, **extra):
        return self.c.post("/api/login", json={"role": role, "password": password, **extra})

    def bearer(self, resp):
        return {"Authorization": "Bearer " + resp.get_json()["token"]}

    def test_api_needs_login(self):
        for path in ("/api/assignments", "/api/users", "/api/health", "/api/assignments/1/analysis", "/api/sscd/evaluation"):
            self.assertEqual(self.c.get(path).status_code, 401, path)

    def test_forged_role_header_does_not_help(self):
        self.assertEqual(self.c.get("/api/assignments", headers={"X-Role": "instructor"}).status_code, 401)

    def test_page_and_student_names_are_public(self):
        self.assertEqual(self.c.get("/").status_code, 302)
        self.assertEqual(self.c.get("/", follow_redirects=True).status_code, 200)
        self.assertEqual(self.c.get("/index.html").status_code, 200)
        names = self.c.get("/api/login/students").get_json()
        self.assertTrue(names and set(names[0]) == {"user_id", "name"})   # no roles or other fields

    def test_landing_page_is_public(self):
        r = self.c.get("/landing/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Try Codelens", r.data)
        for asset in ("/landing/styles.css", "/landing/hero.js"):
            self.assertEqual(self.c.get(asset).status_code, 200, asset)
        self.assertEqual(self.c.get("/landing").status_code, 308)   # redirects to /landing/

    def test_wrong_password_is_refused(self):
        self.assertEqual(self.login("instructor", "nope").status_code, 401)
        self.assertEqual(self.login("instructor", STUDENT).status_code, 401)   # student password is not the teacher one
        self.assertEqual(self.login("student", TEACHER, user_id=self.student["user_id"]).status_code, 401)
        self.assertEqual(self.login("admin", TEACHER).status_code, 401)
        self.assertEqual(self.c.post("/api/login", json={}).status_code, 401)

    def test_teacher_login_reaches_instructor_pages(self):
        r = self.login("instructor", TEACHER)
        self.assertEqual(r.status_code, 200)
        h = self.bearer(r)
        self.assertEqual(self.c.get("/api/me", headers=h).get_json()["role"], "instructor")
        self.assertEqual(self.c.get("/api/assignments/1/analysis", headers=h).status_code, 200)

    def test_student_login_is_limited(self):
        r = self.login("student", STUDENT, user_id=self.student["user_id"])
        self.assertEqual(r.status_code, 200)
        h = self.bearer(r)
        self.assertEqual(self.c.get("/api/assignments/1/analysis", headers=h).status_code, 403)
        self.assertEqual(self.c.get("/api/sscd/evaluation", headers=h).status_code, 403)
        mine = self.c.get("/api/assignments/1/submissions", headers=h).get_json()
        self.assertTrue(all(s["user_id"] == self.student["user_id"] for s in mine))

    def test_student_cannot_pretend_to_be_someone_else(self):
        r = self.login("student", STUDENT, user_id=self.student["user_id"])
        h = dict(self.bearer(r), **{"X-Role": "instructor", "X-User-Id": "999"})
        self.assertEqual(self.c.get("/api/assignments/1/analysis", headers=h).status_code, 403)
        others = [s for s in services.list_submissions(assignment_id=1) if s["user_id"] != self.student["user_id"]]
        if others:
            self.assertEqual(self.c.get("/api/submissions/%d" % others[0]["submission_id"], headers=h).status_code, 403)

    def test_student_needs_a_real_account(self):
        self.assertEqual(self.login("student", STUDENT, user_id=987654).status_code, 400)

    def test_logout_ends_the_session(self):
        h = self.bearer(self.login("instructor", TEACHER))
        self.assertEqual(self.c.post("/api/logout", headers=h).status_code, 200)
        self.assertEqual(self.c.get("/api/me", headers=h).status_code, 401)

    def test_repeated_wrong_passwords_are_throttled(self):
        for _ in range(auth.MAX_FAILURES):
            self.assertEqual(self.login("instructor", "bad").status_code, 401)
        self.assertEqual(self.login("instructor", TEACHER).status_code, 429)

    def test_passwords_are_not_stored_in_the_repository(self):
        src = open(auth.__file__, encoding="utf-8").read()
        self.assertNotIn(TEACHER, src)
        self.assertNotIn(STUDENT, src)


if __name__ == "__main__":
    unittest.main()
