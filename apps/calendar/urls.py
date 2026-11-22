from django.urls import path
from . import views

app_name = "calendar"
urlpatterns = [
    path("members/", views.CalendarMembers.as_view(), name="members"),
    path("invitations/", views.CalendarInvitations.as_view(), name="invitations"),
    path("invitations/<int:pk>/", views.CalendarInvitationResponse.as_view(), name="invitation-response"),
    path("<int:pk>/invite/", views.CalendarInvite.as_view(), name="invite"),
    path("", views.CalendarList.as_view(), name="list"),
    path("<int:pk>/", views.CalendarDetail.as_view(), name="detail"),
]
