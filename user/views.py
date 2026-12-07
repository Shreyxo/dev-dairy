from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.db.models import Q
from django.contrib import messages
from django.contrib.auth.hashers import make_password, check_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from dev_dairy.media_utils import process_uploaded_image, sanitize_external_url
from user.models import User, Follow
from blog.models import Blog, Like


def register_view(request):
    if request.session.get('user_id'):
        return redirect('blog:blog_list')

    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')

        if not all([first_name, last_name, name, email, password]):
            return render(request, 'user/register.html', {'error': 'All fields are required'})

        try:
            validate_email(email)
        except ValidationError:
            return render(request, 'user/register.html', {'error': 'Enter a valid email address'})

        if User.objects.filter(email__iexact=email).exists():
            return render(request, 'user/register.html', {'error': 'Email already exists'})

        if User.objects.filter(name__iexact=name).exists():
            return render(request, 'user/register.html', {'error': 'Username already exists'})

        if password != confirm_password:
            return render(request, 'user/register.html', {'error': 'Passwords do not match'})

        try:
            validate_password(password)
        except ValidationError as exc:
            return render(request, 'user/register.html', {'error': exc.messages[0]})

        is_weblog_admin = email == 'weblog-admin@gmail.com'
        user = User(
            first_name=first_name,
            last_name=last_name,
            name=name,
            email=email,
            password=make_password(password),
            is_admin=is_weblog_admin,
            is_verified=is_weblog_admin,
        )
        user.save()
        request.session.cycle_key()
        request.session['user_id'] = user.id
        request.session['user_name'] = user.name
        return redirect('blog:blog_list')
    return render(request, 'user/register.html')


def login_view(request):
    if request.session.get('user_id'):
        return redirect('blog:blog_list')

    if request.method == "POST":
        name = request.POST.get('name', '').strip()
        password = request.POST.get('password', '')

        user = User.objects.filter(name=name).first() or User.objects.filter(email__iexact=name).first()

        if user is not None and check_password(password, user.password):
            if user.email.lower() == 'weblog-admin@gmail.com' and (not user.is_admin or not user.is_verified):
                user.is_admin = True
                user.is_verified = True
                user.save(update_fields=['is_admin', 'is_verified'])
            request.session.cycle_key()
            request.session['user_id'] = user.id
            request.session['user_name'] = user.name
            request.session['user_email'] = user.email
            return redirect('blog:blog_list')
        else:
            return render(request, 'user/login.html', {'error': 'Invalid credentials'})
    return render(request, 'user/login.html')


def logout_view(request):
    request.session.flush()
    messages.success(request, "You have been logged out successfully.")
    return redirect('user:login')


def profile(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('user:login')

    user_obj = User.objects.filter(id=user_id).first()
    if not user_obj:
        return redirect('user:login')

    blogs = Blog.objects.filter(created_by=user_obj).order_by('-created_at')
    blog_count = blogs.count()
    published_count = blogs.filter(status='published').count()

    total_likes = Like.objects.filter(blog__in=blogs).count()

    return render(request, 'user/profile.html', {
        'blogs': blogs,
        'blog_count': blog_count,
        'published_count': published_count,
        'total_likes': total_likes,
        'user': user_obj
    })


def user_search(request):
    query = request.GET.get('q', '').strip()
    users = []
    current_user_id = request.session.get('user_id')

    if query:
        users = User.objects.filter(name__icontains=query).exclude(id=current_user_id)[:10]

    return render(request, 'user/search.html', {
        'query': query,
        'users': users,
        'logged_in_user': User.objects.filter(id=current_user_id).first() if current_user_id else None
    })


def view_user(request, user_id):
    viewed_user = get_object_or_404(User, id=user_id)
    current_user_id = request.session.get('user_id')
    logged_in_user = User.objects.filter(id=current_user_id).first() if current_user_id else None

    blogs = Blog.objects.filter(created_by=viewed_user, status='published').order_by('-created_at')
    blog_count = blogs.count()
    total_likes = Like.objects.filter(blog__in=blogs).count()
    is_following = False
    if logged_in_user and logged_in_user.id != viewed_user.id:
        is_following = Follow.objects.filter(follower=logged_in_user, following=viewed_user).exists()

    return render(request, 'user/view_user.html', {
        'viewed_user': viewed_user,
        'blogs': blogs,
        'blog_count': blog_count,
        'total_likes': total_likes,
        'logged_in_user': logged_in_user,
        'is_following': is_following,
        'follower_count': viewed_user.follower_count,
        'following_count': viewed_user.following_count,
    })


def toggle_follow(request, user_id):
    current_user_id = request.session.get('user_id')
    if not current_user_id:
        return JsonResponse({'error': 'Login required'}, status=401)
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request'}, status=400)

    current_user = User.objects.filter(id=current_user_id).first()
    if not current_user:
        return JsonResponse({'error': 'Login required'}, status=401)

    target_user = get_object_or_404(User, id=user_id)
    if current_user.id == target_user.id:
        return JsonResponse({'error': 'Cannot follow yourself'}, status=400)

    follow_obj, created = Follow.objects.get_or_create(follower=current_user, following=target_user)
    if not created:
        follow_obj.delete()
        is_following = False
    else:
        is_following = True

    return JsonResponse({
        'following': is_following,
        'follower_count': target_user.follower_count,
        'has_blue_tick': target_user.has_blue_tick,
    })


def admin_panel(request):
    current_user_id = request.session.get('user_id')
    if not current_user_id:
        return redirect('user:login')

    admin_user = User.objects.filter(id=current_user_id).first()
    if not admin_user or not admin_user.has_admin_access:
        return redirect('blog:blog_list')

    query = request.GET.get('q', '').strip()
    users = User.objects.all().order_by('-is_verified', 'name')
    if query:
        users = users.filter(Q(name__icontains=query) | Q(email__icontains=query))

    return render(request, 'user/admin_panel.html', {
        'user': admin_user,
        'users': users,
        'query': query,
        'total_users': User.objects.count(),
        'verified_count': User.objects.filter(is_verified=True).count(),
    })


def toggle_verify(request, user_id):
    current_user_id = request.session.get('user_id')
    if not current_user_id:
        return JsonResponse({'error': 'Login required'}, status=401)
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request'}, status=400)

    current_user = User.objects.filter(id=current_user_id).first()
    if not current_user or not current_user.has_admin_access:
        return JsonResponse({'error': 'Admin access required'}, status=403)

    target_user = get_object_or_404(User, id=user_id)
    target_user.is_verified = not target_user.is_verified
    target_user.save(update_fields=['is_verified'])

    return JsonResponse({
        'is_verified': target_user.is_verified,
        'has_blue_tick': target_user.has_blue_tick,
        'verified_count': User.objects.filter(is_verified=True).count(),
    })


def delete_user(request, user_id):
    current_user_id = request.session.get('user_id')
    if not current_user_id:
        return JsonResponse({'error': 'Login required'}, status=401)
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid request'}, status=400)

    current_user = User.objects.filter(id=current_user_id).first()
    if not current_user or not current_user.has_admin_access:
        return JsonResponse({'error': 'Admin access required'}, status=403)

    target_user = get_object_or_404(User, id=user_id)
    if target_user.id == current_user.id:
        return JsonResponse({'error': 'You cannot delete your own account from here'}, status=400)

    # Remove cover images of the target's posts (cascades delete blogs/likes/comments next)
    for blog in target_user.blogs.all():
        if blog.img:
            try:
                blog.img.delete(save=False)
            except Exception:
                pass

    target_user.delete()

    return JsonResponse({
        'success': True,
        'deleted_user_id': user_id,
    })


def edit_profile(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('user:login')

    user_obj = User.objects.filter(id=user_id).first()
    if not user_obj:
        return redirect('user:login')

    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        if not name:
            return render(request, 'user/edit_profile.html', {
                'user': user_obj,
                'error': 'Display name is required'
            })

        if User.objects.filter(name__iexact=name).exclude(id=user_obj.id).exists():
            return render(request, 'user/edit_profile.html', {
                'user': user_obj,
                'error': 'Username already exists'
            })

        social_fields = ('github', 'instagram', 'facebook', 'twitter', 'linkedin', 'website')
        cleaned_links = {}
        for field in social_fields:
            safe_url = sanitize_external_url(request.POST.get(field, ''))
            if safe_url is None:
                return render(request, 'user/edit_profile.html', {
                    'user': user_obj,
                    'error': f'Please enter a valid http:// or https:// URL for {field.title()}'
                })
            cleaned_links[field] = safe_url

        user_obj.name = name
        user_obj.bio = request.POST.get('bio', '')
        for field, safe_url in cleaned_links.items():
            setattr(user_obj, field, safe_url)

        profile_pic = request.FILES.get('profile_pic')
        if profile_pic:
            processed, img_error = process_uploaded_image(
                profile_pic, prefix=f'user_{user_obj.id}', max_size=(512, 512)
            )
            if img_error:
                return render(request, 'user/edit_profile.html', {
                    'user': user_obj,
                    'error': img_error
                })

            if user_obj.profile_pic:
                try:
                    user_obj.profile_pic.delete(save=False)
                except Exception:
                    pass
            user_obj.profile_pic = processed
        elif request.POST.get('remove_pic'):
            if user_obj.profile_pic:
                try:
                    user_obj.profile_pic.delete(save=False)
                except Exception:
                    pass
            user_obj.profile_pic = None

        try:
            user_obj.save()
            messages.success(request, 'Profile updated successfully')
            return redirect('user:profile')
        except Exception:
            return render(request, 'user/edit_profile.html', {
                'user': user_obj,
                'error': 'Failed to save profile. Please try again.'
            })

    return render(request, 'user/edit_profile.html', {'user': user_obj})


def delete_account(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('user:login')

    user_obj = User.objects.filter(id=user_id).first()
    if not user_obj:
        request.session.flush()
        return redirect('user:login')

    if request.method != 'POST':
        return redirect('user:edit_profile')

    if user_obj.profile_pic:
        try:
            user_obj.profile_pic.delete(save=False)
        except Exception:
            pass

    for blog in user_obj.blogs.all():
        if blog.img:
            try:
                blog.img.delete(save=False)
            except Exception:
                pass

    user_obj.delete()
    request.session.flush()
    messages.success(request, "Your account has been permanently deleted.")
    return redirect('user:login')
