import io
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from blog.models import Blog
from .models import User, MediaFile, Follow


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


@override_settings(DEBUG=True, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)
class FollowAndBlueTickTests(TestCase):
    def setUp(self):
        self.follower = User.objects.create(
            first_name='Fan', last_name='One', name='fanone', email='fan@example.com', password='pw'
        )
        self.author = User.objects.create(
            first_name='Star', last_name='Author', name='starauthor', email='star@example.com', password='pw'
        )
        self.other = User.objects.create(
            first_name='Other', last_name='Writer', name='otherwriter', email='other@example.com', password='pw'
        )
        session = self.client.session
        session['user_id'] = self.follower.id
        session.save()

    def test_follow_unfollow_and_following_feed_tab(self):
        self.assertEqual(self.author.follower_count, 0)
        self.assertFalse(self.author.has_blue_tick)

        # Follow author
        resp = self.client.post(reverse('user:toggle_follow', args=[self.author.id]))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data['following'])
        self.assertEqual(data['follower_count'], 1)
        self.assertFalse(data['has_blue_tick'])

        # Prevent self-follow
        self_resp = self.client.post(reverse('user:toggle_follow', args=[self.follower.id]))
        self.assertEqual(self_resp.status_code, 400)

        # Following feed tab filters to followed author only
        Blog.objects.create(title='Star Post', content='<p>Hi</p>', status='published', created_by=self.author)
        Blog.objects.create(title='Other Post', content='<p>Hey</p>', status='published', created_by=self.other)

        feed_resp = self.client.get(reverse('blog:blog_list') + '?tab=following')
        self.assertEqual(feed_resp.status_code, 200)
        feed_html = feed_resp.content.decode('utf-8')
        self.assertIn('Star Post', feed_html)
        self.assertNotIn('Other Post', feed_html)

        # Unfollow author
        unfollow_resp = self.client.post(reverse('user:toggle_follow', args=[self.author.id]))
        self.assertEqual(unfollow_resp.status_code, 200)
        self.assertFalse(unfollow_resp.json()['following'])
        self.assertEqual(self.author.follower_count, 0)

    def test_blue_tick_admin_grant_and_revoke(self):
        Blog.objects.create(title='Verified Post', content='<p>Check</p>', status='published', created_by=self.author)

        # Non-admin cannot access admin panel or toggle_verify
        denied_panel = self.client.get(reverse('user:admin_panel'))
        self.assertEqual(denied_panel.status_code, 302)
        denied_verify = self.client.post(reverse('user:toggle_verify', args=[self.author.id]))
        self.assertEqual(denied_verify.status_code, 403)

        # Registering/logging in with weblog-admin@gmail.com grants admin access
        admin_user = User.objects.create(
            name='Weblog-admin',
            email='weblog-admin@gmail.com',
            password='pw',
        )
        self.assertTrue(admin_user.has_admin_access)

        session = self.client.session
        session['user_id'] = admin_user.id
        session.save()

        panel_resp = self.client.get(reverse('user:admin_panel'))
        self.assertEqual(panel_resp.status_code, 200)
        self.assertIn('Manage Blue Tick Verifications', panel_resp.content.decode('utf-8'))

        # Admin grants blue tick to author
        grant_resp = self.client.post(reverse('user:toggle_verify', args=[self.author.id]))
        self.assertEqual(grant_resp.status_code, 200)
        self.assertTrue(grant_resp.json()['is_verified'])
        self.assertTrue(grant_resp.json()['has_blue_tick'])

        self.author.refresh_from_db()
        self.assertTrue(self.author.has_blue_tick)

        view_html = self.client.get(reverse('user:view_user', args=[self.author.id])).content.decode('utf-8')
        self.assertIn('profile-verified-badge', view_html)
        self.assertIn('Remove Blue Tick', view_html)
        self.assertIn('fill="#1d9bf0"', view_html)

        home_html = self.client.get(reverse('blog:blog_list')).content.decode('utf-8')
        self.assertIn('fill="#1d9bf0"', home_html)

        search_html = self.client.get(reverse('user:search') + '?q=starauthor').content.decode('utf-8')
        self.assertIn('fill="#1d9bf0"', search_html)

        # Admin revokes blue tick
        revoke_resp = self.client.post(reverse('user:toggle_verify', args=[self.author.id]))
        self.assertEqual(revoke_resp.status_code, 200)
        self.assertFalse(revoke_resp.json()['is_verified'])
        self.author.refresh_from_db()
        self.assertFalse(self.author.has_blue_tick)

    def test_ensure_user_schema_is_idempotent_and_promotes_weblog_admin(self):
        from user.schema import ensure_user_schema

        admin_user = User.objects.create(
            name='Weblog-admin',
            email='weblog-admin@gmail.com',
            password='pw',
            is_admin=False,
            is_verified=False,
        )
        ensure_user_schema(force=True)
        admin_user.refresh_from_db()
        self.assertTrue(admin_user.is_admin)
        self.assertTrue(admin_user.is_verified)


@override_settings(DEBUG=False, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)
class DeleteAccountTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            first_name='Del', last_name='User', name='deluser', email='del@example.com', password='pw'
        )
        self.other = User.objects.create(
            first_name='Stay', last_name='User', name='stayuser', email='stay@example.com', password='pw'
        )
        session = self.client.session
        session['user_id'] = self.user.id
        session.save()

    def test_user_can_delete_account_and_cascades_posts_and_media(self):
        avatar = SimpleUploadedFile('avatar.jpg', make_test_image('JPEG'), content_type='image/jpeg')
        self.client.post(reverse('user:edit_profile'), {'name': 'deluser', 'profile_pic': avatar})
        self.user.refresh_from_db()

        blog_img = SimpleUploadedFile('cover.png', make_test_image('PNG'), content_type='image/png')
        blog = Blog.objects.create(
            title='Doomed Post', content='<p>Bye</p>', status='published', img=blog_img, created_by=self.user
        )
        Follow.objects.create(follower=self.user, following=self.other)
        self.assertEqual(MediaFile.objects.count(), 2)

        # Profile and Edit Profile show Delete Account controls
        self.assertIn(reverse('user:delete_account'), self.client.get(reverse('user:profile')).content.decode('utf-8'))
        self.assertIn(reverse('user:delete_account'), self.client.get(reverse('user:edit_profile')).content.decode('utf-8'))

        # GET does not delete account
        get_resp = self.client.get(reverse('user:delete_account'))
        self.assertEqual(get_resp.status_code, 302)
        self.assertTrue(User.objects.filter(id=self.user.id).exists())

        # POST deletes user, blogs, follows, media, and clears session
        post_resp = self.client.post(reverse('user:delete_account'), follow=True)
        self.assertEqual(post_resp.status_code, 200)
        self.assertIn('permanently deleted', post_resp.content.decode('utf-8'))
        self.assertFalse(User.objects.filter(id=self.user.id).exists())
        self.assertFalse(Blog.objects.filter(id=blog.id).exists())
        self.assertEqual(Follow.objects.count(), 0)
        self.assertEqual(MediaFile.objects.count(), 0)
        self.assertNotIn('user_id', self.client.session)
        self.assertTrue(User.objects.filter(id=self.other.id).exists())


@override_settings(DEBUG=False, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)
class UserSecurityTests(TestCase):
    def test_register_validation_case_insensitive_duplicate_and_session_rotation(self):
        from django.contrib.auth.hashers import make_password

        # Reject weak password
        weak_resp = self.client.post(reverse('user:register'), {
            'first_name': 'A', 'last_name': 'B', 'name': 'alice',
            'email': 'Alice@Example.com', 'password': '123', 'confirm_password': '123',
        })
        self.assertEqual(weak_resp.status_code, 200)
        self.assertFalse(User.objects.filter(name='alice').exists())

        # Strong registration succeeds and normalizes email to lowercase
        ok_resp = self.client.post(reverse('user:register'), {
            'first_name': 'Alice', 'last_name': 'Smith', 'name': 'alice',
            'email': 'Alice@Example.com', 'password': 'Str0ng!Password#9', 'confirm_password': 'Str0ng!Password#9',
        })
        self.assertEqual(ok_resp.status_code, 302)
        user = User.objects.get(email='alice@example.com')

        # Log out and verify duplicate email check is case-insensitive
        self.client.get(reverse('user:logout'))
        dup_resp = self.client.post(reverse('user:register'), {
            'first_name': 'Alice2', 'last_name': 'Smith2', 'name': 'alice2',
            'email': 'ALICE@example.com', 'password': 'Str0ng!Password#9', 'confirm_password': 'Str0ng!Password#9',
        })
        self.assertEqual(dup_resp.status_code, 200)
        self.assertIn('Email already exists', dup_resp.content.decode('utf-8'))

        # Session key rotates on login (session fixation protection)
        user.password = make_password('Str0ng!Password#9')
        user.save(update_fields=['password'])
        self.client.get(reverse('user:login'))
        pre_key = self.client.session.session_key
        login_resp = self.client.post(reverse('user:login'), {
            'name': 'alice', 'password': 'Str0ng!Password#9',
        })
        self.assertEqual(login_resp.status_code, 302)
        self.assertNotEqual(self.client.session.session_key, pre_key)

    def test_rejects_javascript_social_links_and_serves_unsafe_media_safely(self):
        user = User.objects.create(
            first_name='Sec', last_name='User', name='secuser', email='sec@example.com', password='pw'
        )
        session = self.client.session
        session['user_id'] = user.id
        session.save()

        bad_url_resp = self.client.post(reverse('user:edit_profile'), {
            'name': 'secuser',
            'github': 'javascript:alert(1)',
        })
        self.assertEqual(bad_url_resp.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.github, '')

        MediaFile.objects.create(
            name='blog_images/legacy.svg',
            content_type='image/svg+xml',
            data=b'<svg onload="alert(1)"></svg>',
        )
        media_resp = self.client.get('/media/blog_images/legacy.svg')
        self.assertEqual(media_resp.status_code, 200)
        self.assertEqual(media_resp['Content-Type'], 'application/octet-stream')
        self.assertEqual(media_resp['Content-Disposition'], 'attachment')
        self.assertEqual(media_resp['X-Content-Type-Options'], 'nosniff')
