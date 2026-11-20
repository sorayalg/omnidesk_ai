from django.urls import path
from . import views

app_name = "tickets"
urlpatterns = [
    path("", views.TicketList.as_view(), name="list"),
    path("<int:pk>/", views.TicketDetail.as_view(), name="detail"),
    path("<int:pk>/reply/", views.TicketReply.as_view(), name="reply"),
    path("<int:pk>/assignment/", views.TicketAssignment.as_view(), name="assignment"),
    path("assignees/", views.TicketAssignees.as_view(), name="assignees"),
    path("mailboxes/", views.MailboxList.as_view(), name="mailboxes"),
    path("mailboxes/<int:pk>/disconnect/", views.MailboxDisconnect.as_view(), name="disconnect"),
    path("gmail/connect/", views.GmailConnect.as_view(), name="connect"),
    path("gmail/callback/", views.GmailCallback.as_view(), name="callback"),
]
