import io
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from blog.models import Blog
from .models import User, MediaFile


def make_test_image(fmt='PNG', size=(800, 600), color=(38, 198, 218)):
    buf = io.BytesIO()
    img = Image.new('RGB', size, color=color)
    img.save(buf, format=fmt)
    return buf.getvalue()


@override_settings(DEBUG=False, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)
class ProfilePictureTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            first_name='Pic',
            last_name='Tester',
            name='pictester',
            email='pic@example.com',
            password='hashedpassword',
        )
        session = self.client.session
        session['user_id'] = self.user.id
        session.save()

    def test_upload_serves_under_absolute_media_url_even_when_debug_false(self):
        upload = SimpleUploadedFile(
            'avatar.png',
            make_test_image('PNG', size=(900, 900)),
            content_type='application/octet-stream',
        )
        resp = self.client.post(reverse('user:edit_profile'), {
            'name': 'pictester',
            'bio': 'Updated bio',
            'profile_pic': upload,
        })
        self.assertEqual(resp.status_code, 302)

        self.user.refresh_from_db()
        self.assertTrue(bool(self.user.profile_pic))
        self.assertTrue(self.user.profile_pic.url.startswith('/media/profile_pics/'))
        self.assertEqual(MediaFile.objects.count(), 1)

        media_resp = self.client.get(self.user.profile_pic.url)
        self.assertEqual(media_resp.status_code, 200)
        self.assertTrue(media_resp['Content-Type'].startswith('image/'))
        served = Image.open(io.BytesIO(media_resp.content))
        self.assertLessEqual(served.width, 512)
        self.assertLessEqual(served.height, 512)

        profile_resp = self.client.get(reverse('user:profile'))
        self.assertIn(self.user.profile_pic.url, profile_resp.content.decode('utf-8'))

        blog = Blog.objects.create(
            title='Pic Blog',
            content='<p>Hello</p>',
            status='published',
            created_by=self.user,
        )
        detail_resp = self.client.get(reverse('blog:blog_detail', args=[blog.id]))
        self.assertIn(self.user.profile_pic.url, detail_resp.content.decode('utf-8'))

    def test_replace_and_remove_profile_picture_cleans_up_storage(self):
        first = SimpleUploadedFile('first.jpg', make_test_image('JPEG'), content_type='image/jpeg')
        self.client.post(reverse('user:edit_profile'), {'name': 'pictester', 'profile_pic': first})
        self.user.refresh_from_db()
        first_name = self.user.profile_pic.name

        second = SimpleUploadedFile('second.jpg', make_test_image('JPEG'), content_type='image/jpeg')
        self.client.post(reverse('user:edit_profile'), {'name': 'pictester', 'profile_pic': second})
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.profile_pic.name, first_name)
        self.assertFalse(MediaFile.objects.filter(name=first_name).exists())
        self.assertEqual(MediaFile.objects.count(), 1)

        self.client.post(reverse('user:edit_profile'), {'name': 'pictester', 'remove_pic': '1'})
        self.user.refresh_from_db()
        self.assertFalse(bool(self.user.profile_pic))
        self.assertEqual(MediaFile.objects.count(), 0)

    def test_rejects_corrupted_image(self):
        bad = SimpleUploadedFile('bad.jpg', b'not-an-image', content_type='image/jpeg')
        resp = self.client.post(reverse('user:edit_profile'), {'name': 'pictester', 'profile_pic': bad})
        self.assertEqual(resp.status_code, 200)
        self.assertIn('valid image', resp.content.decode('utf-8'))
        self.user.refresh_from_db()
        self.assertFalse(bool(self.user.profile_pic))
