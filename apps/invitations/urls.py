from django.urls import path

from .views import InvitationAcceptView, InvitationCancelView, InvitationListCreateView

app_name = "invitations"
urlpatterns = [
    path("accept/", InvitationAcceptView.as_view(), name="accept"),
    path("", InvitationListCreateView.as_view(), name="list-create"),
    path("<int:invitation_id>/cancel/", InvitationCancelView.as_view(), name="cancel"),
]
