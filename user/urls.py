from django.urls import path
from . import views

app_name = 'user'


urlpatterns = [
    path('',views.login_view,name='login'),
    path('register/',views.register_view,name='register'),
    path('logout/',views.logout_view,name='logout'),
    path('profile/',views.profile,name='profile'),
    path('search/',views.user_search,name='search'),
    path('user/<int:user_id>/',views.view_user,name='view_user'),
    path('user/<int:user_id>/follow/',views.toggle_follow,name='toggle_follow'),
    path('user/<int:user_id>/verify/',views.toggle_verify,name='toggle_verify'),
    path('user/<int:user_id>/delete/',views.delete_user,name='delete_user'),
    path('admin-panel/',views.admin_panel,name='admin_panel'),
    path('profile/edit/',views.edit_profile,name='edit_profile'),
    path('account/delete/',views.delete_account,name='delete_account'),
]
