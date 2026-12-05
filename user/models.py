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

    def __str__(self):
        return self.name


class MediaFile(models.Model):
    name = models.CharField(max_length=255, unique=True)
    content_type = models.CharField(max_length=100, default='application/octet-stream')
    data = models.BinaryField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


