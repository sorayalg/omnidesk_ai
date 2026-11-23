from django.urls import path
from . import views, google

app_name = "calendar"
urlpatterns = [
    path("google/", google.Connection.as_view(), name="google-status"),
    path("google/connect/", google.Connect.as_view(), name="google-connect"),
    path("google/callback/", google.Callback.as_view(), name="google-callback"),
    path("<int:pk>/google-meet/", google.Meet.as_view(), name="google-meet"),
    path("members/", views.CalendarMembers.as_view(), name="members"),
    path("invitations/", views.CalendarInvitations.as_view(), name="invitations"),
    path("invitations/<int:pk>/", views.CalendarInvitationResponse.as_view(), name="invitation-response"),
    path("<int:pk>/invite/", views.CalendarInvite.as_view(), name="invite"),
    path("", views.CalendarList.as_view(), name="list"),
    path("<int:pk>/", views.CalendarDetail.as_view(), name="detail"),
]
