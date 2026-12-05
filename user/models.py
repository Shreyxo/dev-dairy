from django.db import models

class User(models.Model):
    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=100)
    bio = models.TextField(blank=True, default='')
    profile_pic = models.ImageField(upload_to='profile_pics/', blank=True, null=True)
    github = models.URLField(blank=True, default='')
    instagram = models.URLField(blank=True, default='')
    facebook = models.URLField(blank=True, default='')
    twitter = models.URLField(blank=True, default='')
    linkedin = models.URLField(blank=True, default='')
    website = models.URLField(blank=True, default='')
    is_verified = models.BooleanField(default=False)
    is_admin = models.BooleanField(default=False)

    def __str__(self):
        return self.name

    @property
    def follower_count(self):
        return self.followers_set.count()

    @property
    def following_count(self):
        return self.following_set.count()

    @property
    def has_blue_tick(self):
        return self.is_verified

    @property
    def has_admin_access(self):
        return self.is_admin or self.email.lower() == 'weblog-admin@gmail.com'


class Follow(models.Model):
    follower = models.ForeignKey(User, on_delete=models.CASCADE, related_name='following_set')
    following = models.ForeignKey(User, on_delete=models.CASCADE, related_name='followers_set')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('follower', 'following')

    def __str__(self):
        return f"{self.follower.name} -> {self.following.name}"


class MediaFile(models.Model):
    name = models.CharField(max_length=255, unique=True)
    content_type = models.CharField(max_length=100, default='application/octet-stream')
    data = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


