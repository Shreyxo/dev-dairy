from django.test import TestCase, override_settings
from django.urls import reverse
from user.models import User
from .models import Blog, Comment, Like


@override_settings(DEBUG=True, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)
class BlogContentAndEmojiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            first_name='Test',
            last_name='User',
            name='testuser',
            email='test@example.com',
            password='hashedpassword',
        )
        session = self.client.session
        session['user_id'] = self.user.id
        session.save()

    def test_create_and_render_blog_with_spaces_divs_and_emojis(self):
        html_content = '<p>Hello &nbsp; world 😀</p><div><br></div><div>Second line 🚀</div>'
        response = self.client.post(reverse('blog:blog_create'), {
            'title': 'Emoji & Spaces Post ✨',
            'content': html_content,
            'category': 'technology',
            'status': 'published',
            'tags': 'django,emoji',
        })
        self.assertEqual(response.status_code, 302)

        blog = Blog.objects.get(title='Emoji & Spaces Post ✨')
        self.assertEqual(blog.content, html_content)

        detail_resp = self.client.get(reverse('blog:blog_detail', args=[blog.id]))
        self.assertEqual(detail_resp.status_code, 200)
        detail_html = detail_resp.content.decode('utf-8')
        self.assertIn(html_content, detail_html)
        self.assertIn('😀', detail_html)
        self.assertIn('🚀', detail_html)
        self.assertNotIn('&lt;div&gt;', detail_html)

    def test_update_page_renders_html_without_escaping_div_tags(self):
        html_content = 'Line 1<div><br></div><div>Line 2 😎</div>'
        blog = Blog.objects.create(
            title='Update Escaping Test',
            content=html_content,
            category='general',
            status='published',
            created_by=self.user,
        )

        update_resp = self.client.get(reverse('blog:blog_update', args=[blog.id]))
        self.assertEqual(update_resp.status_code, 200)
        update_html = update_resp.content.decode('utf-8')
        self.assertIn(f'oninput="syncContent(); markModified(\'content-dot\')"\n            >{html_content}</div>', update_html)
        self.assertIn('😎', update_html)
        self.assertIn('emoji-picker-popup', update_html)

        post_resp = self.client.post(reverse('blog:blog_update', args=[blog.id]), {
            'title': 'Update Escaping Test',
            'content': html_content,
            'category': 'general',
            'status': 'published',
            'tags': '',
        })
        self.assertEqual(post_resp.status_code, 302)
        detail_resp = self.client.get(reverse('blog:blog_detail', args=[blog.id]))
        detail_html = detail_resp.content.decode('utf-8')
        self.assertIn(html_content, detail_html)
        self.assertNotIn('&lt;div&gt;', detail_html)

    def test_rejects_whitespace_only_html_content_but_allows_emoji_only_content(self):
        empty_resp = self.client.post(reverse('blog:blog_create'), {
            'title': 'Empty Body',
            'content': '<div>&nbsp; <br></div>',
            'status': 'published',
        })
        self.assertEqual(empty_resp.status_code, 200)
        self.assertEqual(Blog.objects.filter(title='Empty Body').count(), 0)

        emoji_resp = self.client.post(reverse('blog:blog_create'), {
            'title': 'Emoji Only Body',
            'content': '<p>🔥</p>',
            'status': 'published',
        })
        self.assertEqual(emoji_resp.status_code, 302)
        self.assertEqual(Blog.objects.filter(title='Emoji Only Body').count(), 1)

    def test_responsive_templates_render_cleanly(self):
        blog = Blog.objects.create(
            title='Responsive Check',
            content='<p>Content</p>',
            category='technology',
            status='published',
            created_by=self.user,
        )
        for url in [
            reverse('blog:blog_list'),
            reverse('blog:blog_create'),
            reverse('blog:blog_detail', args=[blog.id]),
            reverse('blog:blog_update', args=[blog.id]),
            reverse('user:profile'),
            reverse('user:edit_profile'),
            reverse('user:view_user', args=[self.user.id]),
            reverse('user:search'),
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'Failed on {url}')
            html = resp.content.decode('utf-8')
            self.assertIn('name="viewport"', html)
            self.assertIn('toggleSidebarMenu', html)
            self.assertIn('sidebar-drawer', html)
            self.assertIn('toggleTheme', html)
            self.assertIn('weblog-loader', html)
            self.assertIn('showPageLoader', html)
            self.assertIn('WEBL', html)
            self.assertIn(f'href="{reverse("blog:blog_list")}" class="brand"', html)
            self.assertIn('Site is developed and maintained by <span>Sxo</span>', html)
            self.assertNotIn('>WEB<', html)
            self.assertNotIn('.sidebar > * {', html)

        self.client.logout()
        session = self.client.session
        session.flush()
        for url in [reverse('user:login'), reverse('user:register')]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f'Failed on {url}')
            html = resp.content.decode('utf-8')
            self.assertIn('name="viewport"', html)
            self.assertIn('max-width:', html)
            self.assertIn('toggleTheme', html)
            self.assertIn('weblog-loader', html)
            self.assertIn('showPageLoader', html)
            self.assertIn('WEBL', html)
            self.assertIn(f'href="{reverse("blog:blog_list")}" class="brand"', html)
            self.assertIn('Site is developed and maintained by <span>Sxo</span>', html)
            self.assertNotIn('>WEB<', html)

    def test_home_feed_shows_x_style_heading_excerpt_counts_and_detail_link(self):
        blog = Blog.objects.create(
            title='X Style Post Title',
            content='<p>First paragraph &nbsp; with <b>bold</b> text 🚀</p><div>Second line</div>',
            category='technology',
            status='published',
            created_by=self.user,
        )
        Like.objects.create(blog=blog, user=self.user)
        Comment.objects.create(blog=blog, user=self.user, content='Nice post!')

        resp = self.client.get(reverse('blog:blog_list'))
        self.assertEqual(resp.status_code, 200)
        html_body = resp.content.decode('utf-8')
        self.assertIn('x-post', html_body)
        self.assertIn('X Style Post Title', html_body)
        self.assertIn('First paragraph with bold text 🚀 Second line', html_body)
        self.assertIn(reverse('blog:blog_detail', args=[blog.id]), html_body)

    def test_owner_can_delete_post_and_others_cannot(self):
        other = User.objects.create(
            first_name='Other', last_name='User', name='otheruser', email='other@example.com', password='pw'
        )
        other_blog = Blog.objects.create(
            title='Other Post', content='<p>Keep me</p>', status='published', created_by=other
        )
        my_blog = Blog.objects.create(
            title='My Deletable Post', content='<p>Delete me</p>', status='published', created_by=self.user
        )

        # GET does not delete
        get_resp = self.client.get(reverse('blog:blog_delete', args=[my_blog.id]))
        self.assertEqual(get_resp.status_code, 302)
        self.assertTrue(Blog.objects.filter(id=my_blog.id).exists())

        # Non-owner POST cannot delete
        forbidden_resp = self.client.post(reverse('blog:blog_delete', args=[other_blog.id]))
        self.assertEqual(forbidden_resp.status_code, 302)
        self.assertTrue(Blog.objects.filter(id=other_blog.id).exists())

        # Owner sees custom delete modal UI on detail, feed, update, and profile, and POST deletes post
        delete_url = reverse('blog:blog_delete', args=[my_blog.id])
        for page_url in [
            reverse('blog:blog_list'),
            reverse('blog:blog_detail', args=[my_blog.id]),
            reverse('blog:blog_update', args=[my_blog.id]),
            reverse('user:profile'),
        ]:
            page_html = self.client.get(page_url).content.decode('utf-8')
            self.assertIn(delete_url, page_html)
            self.assertIn('id="delete-post-modal"', page_html)
            self.assertIn('openDeletePostModal', page_html)
            self.assertNotIn('confirm(', page_html)

        del_resp = self.client.post(delete_url, {
            'next': reverse('blog:blog_list'),
        })
        self.assertEqual(del_resp.status_code, 302)
        self.assertEqual(del_resp.url, reverse('blog:blog_list'))
        self.assertFalse(Blog.objects.filter(id=my_blog.id).exists())

    def test_sanitizes_xss_payloads_in_blog_content(self):
        dirty = (
            '<p>Safe <b>text</b> 😀</p>'
            '<script>alert("xss")</script>'
            '<img src="x" onerror="alert(1)">'
            '<svg onload="alert(2)"><circle/></svg>'
            '<a href="javascript:alert(3)" target="_blank">BadLink</a>'
            '<a href="https://example.com" target="_blank">GoodLink</a>'
        )
        resp = self.client.post(reverse('blog:blog_create'), {
            'title': 'XSS Prevention',
            'content': dirty,
            'status': 'published',
        })
        self.assertEqual(resp.status_code, 302)
        blog = Blog.objects.get(title='XSS Prevention')
        self.assertNotIn('<script', blog.content.lower())
        self.assertNotIn('alert(', blog.content)
        self.assertNotIn('onerror', blog.content.lower())
        self.assertNotIn('<svg', blog.content.lower())
        self.assertNotIn('javascript:', blog.content.lower())
        self.assertIn('<p>Safe <b>text</b> 😀</p>', blog.content)
        self.assertIn('href="https://example.com"', blog.content)
        self.assertIn('rel="noopener noreferrer"', blog.content)

    def test_draft_access_control_like_method_and_cover_image_validation(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        other = User.objects.create(
            first_name='Other', last_name='User', name='otherauthor', email='oa@example.com', password='pw'
        )
        draft = Blog.objects.create(
            title='Private Draft', content='<p>Secret</p>', status='draft', created_by=other
        )
        # Non-owner cannot view or interact with another user's draft
        self.assertEqual(self.client.get(reverse('blog:blog_detail', args=[draft.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('blog:toggle_like', args=[draft.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse('blog:add_comment', args=[draft.id]), {'content': 'hi'}).status_code, 404)

        # GET cannot toggle like
        pub = Blog.objects.create(
            title='Public Post', content='<p>Open</p>', status='published', created_by=other
        )
        self.assertEqual(self.client.get(reverse('blog:toggle_like', args=[pub.id])).status_code, 405)
        self.assertEqual(self.client.get(reverse('blog:add_comment', args=[pub.id])).status_code, 405)

        # Malicious SVG cover upload is rejected
        svg_file = SimpleUploadedFile('evil.svg', b'<svg onload="alert(1)"></svg>', content_type='image/svg+xml')
        bad_resp = self.client.post(reverse('blog:blog_create'), {
            'title': 'SVG Upload Attempt',
            'content': '<p>Body</p>',
            'status': 'published',
            'cover_image': svg_file,
        })
        self.assertEqual(bad_resp.status_code, 200)
        self.assertEqual(Blog.objects.filter(title='SVG Upload Attempt').count(), 0)


@override_settings(DEBUG=True, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)
class BlogTagsVisibilityAndSearchTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            first_name='Tag',
            last_name='Tester',
            name='tagtester',
            email='tags@example.com',
            password='pw',
        )
        session = self.client.session
        session['user_id'] = self.user.id
        session.save()

        self.django_post = Blog.objects.create(
            title='Building APIs',
            content='<p>Backend guide</p>',
            category='technology',
            status='published',
            tags='django,python,api',
            created_by=self.user,
        )
        self.js_post = Blog.objects.create(
            title='Frontend Patterns',
            content='<p>UI guide</p>',
            category='technology',
            status='published',
            tags='javascript,frontend',
            created_by=self.user,
        )
        self.java_post = Blog.objects.create(
            title='JVM Deep Dive',
            content='<p>Memory model</p>',
            category='technology',
            status='published',
            tags='java,backend',
            created_by=self.user,
        )
        self.related_python_post = Blog.objects.create(
            title='Async Workers',
            content='<p>Task queues</p>',
            category='technology',
            status='published',
            tags='python,django',
            created_by=self.user,
        )
        self.draft_tagged = Blog.objects.create(
            title='Secret Django Draft',
            content='<p>Hidden</p>',
            category='technology',
            status='draft',
            tags='django',
            created_by=self.user,
        )

    def test_tags_are_normalized_on_create_and_visible_across_post_views(self):
        resp = self.client.post(reverse('blog:blog_create'), {
            'title': 'Normalized Tags Post',
            'content': '<p>Hello tags</p>',
            'category': 'technology',
            'status': 'published',
            'tags': ' #Django , Python, django, , #web ',
        })
        self.assertEqual(resp.status_code, 302)
        created = Blog.objects.get(title='Normalized Tags Post')
        self.assertEqual(created.tags, 'Django,Python,web')
        self.assertEqual(created.tag_list, ['Django', 'Python', 'web'])

        home_html = self.client.get(reverse('blog:blog_list')).content.decode('utf-8')
        self.assertIn('#Django', home_html)
        self.assertIn('#Python', home_html)
        self.assertIn('#web', home_html)
        self.assertIn('?tag=Django', home_html)

        detail_html = self.client.get(reverse('blog:blog_detail', args=[created.id])).content.decode('utf-8')
        self.assertIn('#Django', detail_html)
        self.assertIn('#Python', detail_html)
        self.assertIn('#web', detail_html)

        profile_html = self.client.get(reverse('user:profile')).content.decode('utf-8')
        self.assertIn('#Django', profile_html)

        view_user_html = self.client.get(reverse('user:view_user', args=[self.user.id])).content.decode('utf-8')
        self.assertIn('#Django', view_user_html)

    def test_search_query_finds_posts_by_related_tags_and_title(self):
        resp = self.client.get(reverse('blog:blog_list'), {'search': '#python'})
        self.assertEqual(resp.status_code, 200)
        html_body = resp.content.decode('utf-8')
        self.assertIn('Building APIs', html_body)
        self.assertIn('Async Workers', html_body)
        self.assertNotIn('Frontend Patterns', html_body)
        self.assertNotIn('JVM Deep Dive', html_body)
        self.assertNotIn('Secret Django Draft', html_body)

        # Title search still works alongside tag search
        title_resp = self.client.get(reverse('blog:blog_list'), {'search': 'Frontend'})
        title_html = title_resp.content.decode('utf-8')
        self.assertIn('Frontend Patterns', title_html)
        self.assertNotIn('Building APIs', title_html)

    def test_tag_filter_matches_exact_tag_case_insensitively(self):
        resp = self.client.get(reverse('blog:blog_list'), {'tag': 'JAVA'})
        self.assertEqual(resp.status_code, 200)
        html_body = resp.content.decode('utf-8')
        self.assertIn('JVM Deep Dive', html_body)
        # Must not match 'javascript' substring
        self.assertNotIn('Frontend Patterns', html_body)
        self.assertNotIn('Building APIs', html_body)

    def test_blog_detail_shows_related_posts_by_tags(self):
        resp = self.client.get(reverse('blog:blog_detail', args=[self.django_post.id]))
        self.assertEqual(resp.status_code, 200)
        html_body = resp.content.decode('utf-8')
        self.assertIn('Related Posts by Tags', html_body)
        self.assertIn('Async Workers', html_body)
        self.assertNotIn('Frontend Patterns', html_body)
        self.assertNotIn('Secret Django Draft', html_body)

    def test_previous_post_tags_and_legacy_formats_are_visible_in_editor_and_posts(self):
        other = User.objects.create(
            first_name='Other', last_name='Tag', name='othertag', email='othertag@example.com', password='pw'
        )
        Blog.objects.create(
            title='Other Secret Draft',
            content='<p>Private</p>',
            status='draft',
            tags='topsecret-tag',
            created_by=other,
        )
        legacy_json = Blog.objects.create(
            title='Legacy JSON Tags',
            content='<p>Body</p>',
            status='published',
            tags='["legacy-json", "graphql"]',
            created_by=self.user,
        )
        legacy_space_hash = Blog.objects.create(
            title='Legacy Hashtag List',
            content='<p>Body</p>',
            status='published',
            tags='#docker #kubernetes',
            created_by=self.user,
        )

        self.assertEqual(legacy_json.tag_list, ['legacy-json', 'graphql'])
        self.assertEqual(legacy_space_hash.tag_list, ['docker', 'kubernetes'])

        home_html = self.client.get(reverse('blog:blog_list')).content.decode('utf-8')
        for tag in ('legacy-json', 'graphql', 'docker', 'kubernetes'):
            self.assertIn(f'#{tag}', home_html)

        create_html = self.client.get(reverse('blog:blog_create')).content.decode('utf-8')
        self.assertIn('Previous post tags', create_html)
        self.assertIn('#django', create_html)
        self.assertIn('#legacy-json', create_html)
        self.assertIn('#docker', create_html)
        self.assertNotIn('topsecret-tag', create_html)

        update_html = self.client.get(reverse('blog:blog_update', args=[legacy_json.id])).content.decode('utf-8')
        self.assertIn('Previous post tags', update_html)
        self.assertIn('value="legacy-json,graphql"', update_html)
        self.assertIn('#kubernetes', update_html)
        self.assertNotIn('topsecret-tag', update_html)
