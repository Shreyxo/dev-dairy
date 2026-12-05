import html
import re
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.db.models import Count
from django.utils.html import strip_tags
from .models import Blog, Like, Comment
from user.models import User, Follow


def get_current_user(request):
    user_id = request.session.get('user_id')
    if user_id:
        return User.objects.filter(id=user_id).first()
    return None


def has_visible_content(html_content):
    """Return True if HTML content has non-whitespace text or emojis."""
    plain = strip_tags(html_content).replace('&nbsp;', ' ').replace('\xa0', ' ').strip()
    return bool(plain)


def blog_create(request):
    user_obj = get_current_user(request)
    if not user_obj:
        return redirect('user:login')

    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        content = request.POST.get('content', '').strip()
        cover_image = request.FILES.get('cover_image')
        category = request.POST.get('category', '') or 'general'
        status = request.POST.get('status', 'published')
        tags = request.POST.get('tags', '')

        if not title or not has_visible_content(content):
            return render(request, 'blog/create_blog.html', {
                'user': user_obj,
                'title': title,
                'content': content,
                'error': 'Title and content are required.'
            })

        try:
            Blog.objects.create(
                title=title,
                content=content,
                img=cover_image,
                category=category,
                status=status,
                tags=tags,
                created_by=user_obj,
            )
            return redirect('user:profile')
        except Exception as e:
            return render(request, 'blog/create_blog.html', {
                'user': user_obj,
                'error': f'Failed to publish blog: {str(e)}'
            })

    return render(request, 'blog/create_blog.html', {'user': user_obj})


def blog_list(request):
    search_query = request.GET.get('search', '')
    category = request.GET.get('category', '')
    tab = request.GET.get('tab', 'recommended')
    
    user_obj = get_current_user(request)
    
    blogs = (
        Blog.objects.select_related('created_by')
        .annotate(
            likes_total=Count('likes', distinct=True),
            comments_total=Count('comments', distinct=True),
        )
        .filter(status='published')
    )

    if search_query:
        blogs = blogs.filter(title__icontains=search_query)

    if category:
        blogs = blogs.filter(category=category)

    if tab == 'following' and user_obj:
        blogs = blogs.filter(created_by__followers_set__follower=user_obj).order_by('-created_at')
    elif tab == 'latest':
        blogs = blogs.order_by('-created_at')
    elif tab == 'popular':
        blogs = blogs.order_by('-views', '-created_at')
    else:
        blogs = blogs.order_by('-created_at')

    liked_blog_ids = set()
    if user_obj:
        liked_blog_ids = set(Like.objects.filter(user=user_obj).values_list('blog_id', flat=True))

    for blog in blogs:
        if blog.created_by:
            blog.display_author = blog.created_by.name or 'Anonymous'
            blog.author_verified = blog.created_by.has_blue_tick
            try:
                blog.author_profile_pic = blog.created_by.profile_pic.url if blog.created_by.profile_pic else None
            except Exception:
                blog.author_profile_pic = None
        else:
            blog.display_author = 'Anonymous'
            blog.author_verified = False
            blog.author_profile_pic = None

        spaced_html = re.sub(r'</?(?:p|div|br|li|h[1-6]|blockquote)[^>]*>', ' ', blog.content or '', flags=re.IGNORECASE)
        plain_text = html.unescape(strip_tags(spaced_html)).replace('\xa0', ' ')
        blog.excerpt = ' '.join(plain_text.split())
        blog.user_liked = blog.id in liked_blog_ids
    
    categories = Blog.objects.values_list('category', flat=True).distinct()
    
    return render(request, 'blog/home.html', {
        'blogs': blogs, 
        'search_query': search_query,
        'selected_category': category,
        'current_tab': tab,
        'categories': categories,
        'logged_in_user': user_obj
    })


def blog_delete(request, blog_id):
    user_obj = get_current_user(request)
    if not user_obj:
        return redirect('user:login')
    
    blog = get_object_or_404(Blog, id=blog_id)
    if blog.created_by_id != user_obj.id:
        return redirect('blog:blog_list')

    if request.method != 'POST':
        return redirect('blog:blog_detail', blog_id=blog.id)

    if blog.img:
        try:
            blog.img.delete(save=False)
        except Exception:
            pass

    blog.delete()
    next_url = request.POST.get('next', '')
    if next_url and next_url.startswith('/') and not next_url.startswith('//'):
        return redirect(next_url)
    return redirect('user:profile')


def blog_update(request, blog_id):
    user_obj = get_current_user(request)
    if not user_obj:
        return redirect('user:login')
    
    blog = get_object_or_404(Blog, id=blog_id)
    if blog.created_by_id != user_obj.id:
        return redirect('blog:blog_list')
    
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()
        content = request.POST.get('content', '').strip()
        cover_image = request.FILES.get('cover_image')

        if not title or not has_visible_content(content):
            return render(request, 'blog/update_blog.html', {
                'blog': blog,
                'user': user_obj,
                'error': 'Title and content are required.'
            })

        try:
            blog.title = title
            blog.content = content
            if cover_image:
                blog.img = cover_image
            blog.category = request.POST.get('category', '') or 'general'
            blog.status = request.POST.get('status', 'published')
            blog.tags = request.POST.get('tags', '')
            blog.save()
            return redirect('user:profile')
        except Exception as e:
            return render(request, 'blog/update_blog.html', {
                'blog': blog,
                'user': user_obj,
                'error': f'Failed to update blog: {str(e)}'
            })

    return render(request, 'blog/update_blog.html', {'blog': blog, 'user': user_obj})


def blog_detail(request, blog_id):
    blog = get_object_or_404(Blog, id=blog_id)
    blog.views = (blog.views or 0) + 1
    blog.save()
    
    if blog.created_by:
        blog.display_author = blog.created_by.name or 'Anonymous'
        blog.author_verified = blog.created_by.has_blue_tick
        try:
            blog.author_profile_pic = blog.created_by.profile_pic.url if blog.created_by.profile_pic else None
        except Exception:
            blog.author_profile_pic = None
    else:
        blog.display_author = 'Anonymous'
        blog.author_verified = False
        blog.author_profile_pic = None

    user_obj = get_current_user(request)

    user_liked = False
    is_following_author = False
    if user_obj:
        user_liked = Like.objects.filter(blog=blog, user=user_obj).exists()
        if blog.created_by and user_obj.id != blog.created_by.id:
            is_following_author = Follow.objects.filter(follower=user_obj, following=blog.created_by).exists()

    comments = blog.comments.select_related('user').order_by('-created_at')

    return render(request, 'blog/blog_detail.html', {
        'blog': blog,
        'logged_in_user': user_obj,
        'user_liked': user_liked,
        'is_following_author': is_following_author,
        'comments': comments
    })


def toggle_like(request, blog_id):
    user_obj = get_current_user(request)
    if not user_obj:
        return JsonResponse({'error': 'Login required'}, status=401)
    
    blog = get_object_or_404(Blog, id=blog_id)
    like, created = Like.objects.get_or_create(blog=blog, user=user_obj)
    
    if not created:
        like.delete()
        liked = False
    else:
        liked = True
    
    return JsonResponse({
        'liked': liked,
        'like_count': blog.like_count
    })


def add_comment(request, blog_id):
    user_obj = get_current_user(request)
    if not user_obj:
        return JsonResponse({'error': 'Login required'}, status=401)
    
    if request.method == 'POST':
        content = request.POST.get('content', '').strip()
        if not content:
            return JsonResponse({'error': 'Comment cannot be empty'}, status=400)
        
        blog = get_object_or_404(Blog, id=blog_id)
        comment = Comment.objects.create(blog=blog, user=user_obj, content=content)
        
        return JsonResponse({
            'success': True,
            'comment': {
                'id': comment.id,
                'content': comment.content,
                'user_name': user_obj.name,
                'user_verified': user_obj.has_blue_tick,
                'created_at': comment.created_at.strftime('%b %d, %Y'),
            },
            'comment_count': blog.comment_count
        })
    
    return JsonResponse({'error': 'Invalid request'}, status=400)