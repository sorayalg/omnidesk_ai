// Django extracts this plain JavaScript file into the djangojs catalog.
const gettext = (text) => (window.gettext ? window.gettext(text) : text);
const ngettext = (one, many, count) =>
  window.ngettext
    ? window.ngettext(one, many, count)
    : count === 1
      ? one
      : many;
const interpolate = (format, values) =>
  format.replace(/%\((\w+)\)s/g, (_, key) => String(values[key]));

export const copy = {
  workspaceTagline: gettext("Your team's workspace"),
  footer: gettext("A shared space for great work."),
  startsHere: gettext("It all starts here"),
  yourTeam: gettext("Your team."),
  sharedSpace: gettext("One shared space."),
  loginIntro: gettext(
    "Sign in to your account and keep moving forward with your team.",
  ),
  together: gettext("Together, from idea to done"),
  welcomeBack: gettext("Welcome back"),
  loginTitle: gettext("Sign in to your account"),
  loginHelp: gettext("Enter your work email and password to continue."),
  workEmail: gettext("Work email"),
  password: gettext("Password"),
  show: gettext("Show"),
  hide: gettext("Hide"),
  signIn: gettext("Sign in"),
  signingIn: gettext("Signing in..."),
  needAccount: gettext(
    "Need an account? Ask your organization administrator for an invitation.",
  ),
  tooMany: gettext("Too many attempts. Please wait a moment and try again."),
  invalidLogin: gettext("Unable to sign in. Check your email and password."),
  securityError: gettext(
    "The security check failed. Reload the page and try again.",
  ),
  loginFailed: gettext("Unable to sign in. Please try again later."),
  connectionError: gettext(
    "Unable to connect to the server. Please try again.",
  ),
  yourWorkspace: gettext("Your workspace"),
  welcome: gettext("Welcome"),
  loadingAccount: gettext("Loading your account..."),
  accountError: gettext("Unable to load your account. Please reload the page."),
  email: gettext("Email"),
  name: gettext("Name"),
  organization: gettext("Organization"),
  yourRole: gettext("Your role"),
  workspaceAccess: gettext("Workspace access"),
  activeAccess: gettext("Workspace access is active"),
  inactiveAccess: gettext(
    "Access is inactive. Ask your administrator to check your organization and subscription.",
  ),
  noOrganization: gettext("No organization"),
  notAssigned: gettext("Not assigned"),
  signOut: gettext("Sign out"),
  signingOut: gettext("Signing out..."),
  logoutError: gettext("Unable to sign out. Please try again."),
  admin: gettext("Administrator"),
  organizationAdmin: gettext("Organization administrator"),
  manager: gettext("Manager"),
  agent: gettext("Agent"),
  overview: gettext("Overview"),
  team: gettext("Team"),
  members: gettext("Members"),
  manageMember: gettext("Manage member"),
  memberAccess: gettext("MEMBER ACCESS"),
  closeMember: gettext("Close member settings"),
  accountActive: gettext("Account is active"),
  verificationRequired: gettext(
    "Email verification is required before this account can be activated or promoted to administrator.",
  ),
  activeAdminRequired: gettext(
    "Only an active, verified member can become an administrator.",
  ),
  lastAdminError: gettext(
    "Keep at least one active, verified administrator. Promote another member before stepping down or deactivating this account.",
  ),
  memberMissing: gettext(
    "This member is no longer available. Refresh the list.",
  ),
  memberChangeError: gettext(
    "Unable to update this member. Refresh the list and try again.",
  ),
  memberChangeInterrupted: gettext(
    "Connection interrupted. Refresh members before retrying to check whether the changes were applied.",
  ),
  memberUpdated: gettext("Member access updated."),
  saveMember: gettext("Save changes"),
  savingMember: gettext("Saving changes..."),
  adminHandoverHelp: gettext(
    "Your organization must keep at least one active administrator. You can promote another verified member before changing your own access.",
  ),
  refreshMembers: gettext("Refresh members"),
  membersHelp: gettext(
    "Accounts that have joined your organization, including administrators.",
  ),
  membersLoading: gettext("Loading members..."),
  membersError: gettext("Unable to load members. Select Refresh to try again."),
  membersDenied: gettext(
    "Member information is unavailable. Check your administrator access and organization subscription.",
  ),
  membersEmpty: gettext("No members to display."),
  lastLogin: gettext("Last sign-in"),
  presence: gettext("Presence"),
  devices: gettext("Devices"),
  desktop: gettext("Desktop"),
  mobile: gettext("Mobile"),
  tablet: gettext("Tablet"),
  unknownDevice: gettext("Unknown device"),
  devicesHelp: gettext(
    "Device labels are estimates for currently online sessions.",
  ),
  online: gettext("Online"),
  offline: gettext("Offline"),
  presenceHelp: gettext(
    "Online status is approximate and may update with a delay.",
  ),
  neverSignedIn: gettext("Never signed in"),
  unverified: gettext("Email not verified"),
  unnamedMember: gettext("Name not provided"),
  teamHelp: gettext(
    "View your organization members and manage team invitations.",
  ),
  teamInvitations: gettext("Team invitations"),
  workspace: gettext("Workspace"),
  adminConsole: gettext("Admin console"),
  orgWorkspace: gettext("Organization workspace"),
  yourAccount: gettext("Your account"),
  betterTogether: gettext("Better, together."),
  sidebarNote: gettext("Bring your people into one shared workspace."),
  skipContent: gettext("Skip to content"),
  workspaceNav: gettext("Workspace navigation"),
  atGlance: gettext("YOUR WORKSPACE, AT A GLANCE"),
  overviewHelp: gettext(
    "A little overview. A stronger team. Everything starts here.",
  ),
  inviteTeammate: gettext("Invite a teammate"),
  madeForTeamwork: gettext("MADE FOR TEAMWORK"),
  greatWork: gettext("Great work starts with"),
  rightPeople: gettext("the right people."),
  heroHelp: gettext(
    "Give your team a place to connect, collaborate, and move forward together.",
  ),
  buildTeam: gettext("Build your team"),
  oneWorkspace: gettext("One workspace"),
  endless: gettext("Endless possibilities"),
  activeOrg: gettext("Active organization"),
  inactiveOrg: gettext("Organization is inactive"),
  active: gettext("Active"),
  inactive: gettext("Inactive"),
  subscriptionRequired: gettext("An active subscription is required"),
  totalInvitations: gettext("Total invitations"),
  allStatuses: gettext("All invitation statuses"),
  unavailable: gettext("Unavailable"),
  invitationsHelp: gettext(
    "Invite people to your organization and follow their invitation status.",
  ),
  refresh: gettext("Refresh"),
  loadingInvitations: gettext("Loading invitations..."),
  invitationsError: gettext(
    "Unable to load invitations. Select Refresh to try again.",
  ),
  invitationsDenied: gettext(
    "Team management is unavailable. Check your organization status, subscription, and administrator permissions.",
  ),
  teamStartsHere: gettext("Your team starts here"),
  emptyHelp: gettext(
    "No invitations yet. Invite your first teammate to get things moving.",
  ),
  firstInvitation: gettext("Send your first invitation"),
  emailAddress: gettext("Email address"),
  role: gettext("Role"),
  status: gettext("Status"),
  expires: gettext("Expires"),
  action: gettext("Action"),
  pending: gettext("Pending"),
  accepted: gettext("Accepted"),
  canceled: gettext("Canceled"),
  expired: gettext("Expired"),
  unknown: gettext("Unknown"),
  cancel: gettext("Cancel"),
  previous: gettext("Previous"),
  next: gettext("Next"),
  cancelError: gettext(
    "Unable to cancel this invitation. Refresh the list and try again.",
  ),
  cancelSuccess: gettext(
    "Invitation canceled. The invitation link is no longer valid.",
  ),
  orgDetails: gettext("ORGANIZATION DETAILS"),
  spaceBelongs: gettext("A space that belongs to your team"),
  orgHelp: gettext("Your account and organization details, all in one place."),
  subscription: gettext("Subscription"),
  starts: gettext("Starts"),
  ends: gettext("Ends"),
  noSubscription: gettext("No subscription"),
  growTeam: gettext("GROW YOUR TEAM"),
  inviteHelp: gettext(
    "They will receive an email with a link to create their account.",
  ),
  closeInvite: gettext("Close invitation form"),
  adminHelp: gettext(
    "Administrators can invite people and manage organization access.",
  ),
  sendInvite: gettext("Send invitation"),
  sendingInvite: gettext("Sending invitation..."),
  inviteSuccess: gettext(
    "Invitation sent. Your teammate will receive an email to join your organization.",
  ),
  deliveryError: gettext(
    "Email delivery is unavailable. No invitation was created. Please try again later.",
  ),
  invalidInvite: gettext(
    "Unable to invite this address. Check the email and role; an account or pending invitation may already exist.",
  ),
  inviteError: gettext(
    "Unable to send the invitation. Please try again later.",
  ),
  inviteInterrupted: gettext(
    "Connection interrupted. Refresh the invitation list before retrying to check whether it was created.",
  ),
};

export const welcome = (name) =>
  name ? interpolate(gettext("Welcome, %(name)s"), { name }) : copy.welcome;
export const welcomeBack = (name) =>
  name
    ? interpolate(gettext("Welcome back, %(name)s"), { name })
    : copy.welcomeBack;
export const cancelLabel = (email) =>
  interpolate(gettext("Cancel invitation for %(email)s"), { email });
export const cancelQuestion = (email) =>
  interpolate(
    gettext(
      "Cancel the invitation for %(email)s? Their link will stop working.",
    ),
    { email },
  );
export const subscriptionEnds = (date) =>
  interpolate(gettext("Subscription ends %(date)s"), { date });
export const pageSummary = (page, count) =>
  interpolate(
    ngettext(
      "Page %(page)s - %(count)s invitation",
      "Page %(page)s - %(count)s invitations",
      count,
    ),
    { page, count },
  );

export const membersPageSummary = (page, count) =>
  interpolate(
    ngettext(
      "Page %(page)s - %(count)s member",
      "Page %(page)s - %(count)s members",
      count,
    ),
    { page, count },
  );

export const manageMemberLabel = (email) =>
  interpolate(gettext("Manage access for %(email)s"), { email });
export const confirmMemberChange = (email, role, active) =>
  interpolate(
    gettext(
      "Update access for %(email)s? Role: %(role)s. Account: %(status)s.",
    ),
    { email, role, status: active ? copy.active : copy.inactive },
  );
