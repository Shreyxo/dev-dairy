import json
import re
from django.db import models
from user.models import User


def parse_tags(raw_tags):
    """Split raw tag storage into a deduplicated list of clean tags."""
    if not raw_tags:
        return []
    text = str(raw_tags).strip()
    if not text:
        return []

    raw_parts = []
    if text.startswith('[') and text.endswith(']'):
        try:
            loaded = json.loads(text)
            if isinstance(loaded, list):
                raw_parts = [str(item) for item in loaded]
        except (ValueError, TypeError):
            raw_parts = []

    if not raw_parts:
        for chunk in re.split(r'[,;\n|]+', text):
            chunk = chunk.strip()
            if not chunk:
                continue
            # Support whitespace-separated hashtags like "#django #python"
            if '#' in chunk and re.search(r'\s+#', chunk):
                raw_parts.extend(chunk.split())
            else:
                raw_parts.append(chunk)

    seen = set()
    result = []
    for part in raw_parts:
        cleaned = part.strip().lstrip('#').strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def normalize_tags(raw_tags, max_length=200):
    """Return a clean comma-separated tag string fitting within max_length."""
    kept = []
    current_len = 0
    for tag in parse_tags(raw_tags):
        addition = len(tag) + (1 if kept else 0)
        if current_len + addition > max_length:
            break
        kept.append(tag)
        current_len += addition
    return ','.join(kept)


class Blog(models.Model):

    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('published', 'Published'),
    ]

    title = models.CharField(max_length=200)
    content = models.TextField()
    img = models.ImageField(upload_to='blog_images/', null=True, blank=True)
    category = models.CharField(max_length=100, default='general')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='draft')
    tags = models.CharField(max_length=200, blank=True, default='')
    views = models.IntegerField(default=0)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='blogs')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title

    @property
    def tag_list(self):
        return parse_tags(self.tags)
    
    @property
    def like_count(self):
        return self.likes.count()
    
    @property
    def comment_count(self):
        return self.comments.count()


class Like(models.Model):
    blog = models.ForeignKey(Blog, on_delete=models.CASCADE, related_name='likes')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='blog_likes')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('blog', 'user')


class Comment(models.Model):
    blog = models.ForeignKey(Blog, on_delete=models.CASCADE, related_name='comments')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='blog_comments')
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Comment by {self.user.name} on {self.blog.title}"
