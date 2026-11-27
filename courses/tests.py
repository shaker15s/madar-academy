"""Access control and discussion — the rules the whole product depends on."""

import tempfile
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Comment, Course, Enrollment

User = get_user_model()


def make_course(**overrides) -> Course:
    data = {
        "slug": "intro",
        "title_en": "Intro",
        "title_ar": "مقدمة",
        "instructor": "Tester",
        "price": Decimal("10.00"),
        "video_url": "https://example.com/v.mp4",
    }
    data.update(overrides)
    return Course.objects.create(**data)


class AccessTests(TestCase):
    def setUp(self):
        self.course = make_course()
        self.student = User.objects.create_user("student", "s@example.com", "pass-12345")
        self.url = reverse("courses:detail", args=[self.course.slug])

    def test_course_is_locked_for_visitors(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["unlocked"])
        self.assertNotContains(response, "https://example.com/v.mp4")
        self.assertNotContains(response, 'id="discussion"')

    def test_course_is_locked_for_signed_in_non_buyers(self):
        self.client.force_login(self.student)
        response = self.client.get(self.url)
        self.assertFalse(response.context["unlocked"])
        self.assertNotContains(response, "https://example.com/v.mp4")

    def test_enrolled_student_sees_video_and_discussion(self):
        Enrollment.objects.create(user=self.student, course=self.course)
        self.client.force_login(self.student)
        response = self.client.get(self.url)
        self.assertTrue(response.context["unlocked"])
        self.assertContains(response, "https://example.com/v.mp4")
        self.assertContains(response, 'id="discussion"')

    def test_enrollment_is_per_user(self):
        other = User.objects.create_user("other", "o@example.com", "pass-12345")
        Enrollment.objects.create(user=other, course=self.course)
        self.assertFalse(self.course.is_unlocked_for(self.student))

    def test_staff_can_always_watch(self):
        staff = User.objects.create_user("staff", "t@example.com", "pass-12345", is_staff=True)
        self.assertTrue(self.course.is_unlocked_for(staff))

    def test_price_is_free_or_above_stripe_minimum(self):
        from django.core.exceptions import ValidationError

        self.course.price = Decimal("0.30")
        with self.assertRaises(ValidationError):
            self.course.full_clean()
        self.course.price = Decimal("0")
        self.course.full_clean()  # free is fine

    def test_bilingual_title_follows_language(self):
        self.assertContains(self.client.get("/ar/courses/intro/"), "مقدمة")
        self.assertContains(self.client.get("/en/courses/intro/"), "Intro")


# Uploaded test videos go to a throwaway folder, never the real media/ directory.
@override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix="madar-test-videos-"))
class VideoStreamTests(TestCase):
    def setUp(self):
        self.course = make_course(video_url="")
        self.course.video_file.save("clip.mp4", ContentFile(b"0123456789"), save=True)
        self.student = User.objects.create_user("student", "s@example.com", "pass-12345")
        self.url = reverse("courses:video", args=[self.course.slug])

    def tearDown(self):
        self.course.video_file.delete(save=False)

    def test_non_buyer_gets_403(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_buyer_can_seek_with_range_requests(self):
        Enrollment.objects.create(user=self.student, course=self.course)
        self.client.force_login(self.student)
        response = self.client.get(self.url, HTTP_RANGE="bytes=2-5")
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response.content, b"2345")
        self.assertEqual(response["Content-Range"], "bytes 2-5/10")

    def test_unsatisfiable_range(self):
        Enrollment.objects.create(user=self.student, course=self.course)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.url, HTTP_RANGE="bytes=50-").status_code, 416)


class CommentTests(TestCase):
    def setUp(self):
        self.course = make_course()
        self.student = User.objects.create_user("student", "s@example.com", "pass-12345")
        Enrollment.objects.create(user=self.student, course=self.course)
        self.client.force_login(self.student)
        self.url = reverse("courses:comment", args=[self.course.slug])

    def test_enrolled_student_can_comment_and_reply(self):
        self.client.post(self.url, {"body": "Great lesson"})
        root = Comment.objects.get()
        Comment.objects.filter(pk=root.pk).update(created_at=root.created_at.replace(year=2000))  # skip cooldown
        self.client.post(self.url, {"body": "Thanks!", "parent": root.pk})
        reply = Comment.objects.exclude(pk=root.pk).get()
        self.assertEqual(reply.parent, root)

    def test_reply_to_a_reply_attaches_to_thread_root(self):
        other = User.objects.create_user("other", "o@example.com", "pass-12345")
        root = Comment.objects.create(course=self.course, author=other, body="Q")
        reply = Comment.objects.create(course=self.course, author=other, body="A", parent=root)
        self.client.post(self.url, {"body": "Follow-up", "parent": reply.pk})
        self.assertEqual(Comment.objects.get(body="Follow-up").parent, root)

    def test_non_buyer_cannot_comment(self):
        outsider = User.objects.create_user("outsider", "x@example.com", "pass-12345")
        self.client.force_login(outsider)
        self.assertEqual(self.client.post(self.url, {"body": "hi"}).status_code, 403)
        self.assertFalse(Comment.objects.exists())

    def test_empty_comment_is_rejected(self):
        self.client.post(self.url, {"body": "   "})
        self.assertFalse(Comment.objects.exists())

    def test_cannot_delete_someone_elses_comment(self):
        other = User.objects.create_user("other", "o@example.com", "pass-12345")
        comment = Comment.objects.create(course=self.course, author=other, body="mine")
        url = reverse("courses:comment_delete", args=[self.course.slug, comment.pk])
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(Comment.objects.filter(pk=comment.pk).exists())

    def test_comment_bodies_are_escaped(self):
        Comment.objects.create(course=self.course, author=self.student, body="<script>alert(1)</script>")
        response = self.client.get(reverse("courses:detail", args=[self.course.slug]))
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")
