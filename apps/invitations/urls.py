from django.urls import path

from .views import InvitationCancelView, InvitationListCreateView

app_name = "invitations"
urlpatterns = [
    path("", InvitationListCreateView.as_view(), name="list-create"),
    path("<int:invitation_id>/cancel/", InvitationCancelView.as_view(), name="cancel"),
]
