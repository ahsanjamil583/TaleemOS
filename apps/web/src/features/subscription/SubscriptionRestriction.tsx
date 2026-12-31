import { Button, Card } from "../../shared/ui";

export type RestrictionCode =
  | "PLAN_MODULE_NOT_INCLUDED"
  | "ROLE_PERMISSION_DENIED"
  | "SCHOOL_MODULE_DISABLED"
  | "TRIAL_EXPIRED"
  | "SUBSCRIPTION_EXPIRED"
  | "SUBSCRIPTION_SUSPENDED"
  | "SUBSCRIPTION_CANCELLED"
  | "SUBSCRIPTION_UNASSIGNED";

interface Props {
  code: RestrictionCode;
  route: string;
  planCode?: string;
  moduleLabel?: string;
  isOwner: boolean;
  onNavigate: (path: string) => void;
}

const ROUTE_TO_MODULE: Record<string, { key: string; label: string }> = {
  "/office/library": { key: "library", label: "Library Management" },
  "/office/transport": { key: "transport", label: "Transport Management" },
  "/office/finance": { key: "billing", label: "Fees & Finance" },
  "/office/exams": { key: "exams", label: "Exams & Results" },
  "/roles": { key: "rbac", label: "Roles & Access" },
};

export function resolveRouteRestriction(params: {
  route: string;
  subscriptionStatus?: string;
  planModules?: string[];
  disabledBySchool?: string[];
  trialEndsOn?: string | null;
  currentPeriodEnd?: string | null;
  gracePeriodEndsOn?: string | null;
  expiryEnforced?: boolean;
}): { code: RestrictionCode; moduleLabel?: string } {
  const {
    route,
    subscriptionStatus,
    planModules = [],
    disabledBySchool = [],
    trialEndsOn,
    currentPeriodEnd,
    gracePeriodEndsOn,
    expiryEnforced = false,
  } = params;
  const mod = ROUTE_TO_MODULE[route];

  if (subscriptionStatus === "unassigned") {
    return { code: "SUBSCRIPTION_UNASSIGNED", moduleLabel: mod?.label };
  }
  if (subscriptionStatus === "cancelled") {
    return { code: "SUBSCRIPTION_CANCELLED", moduleLabel: mod?.label };
  }
  if (subscriptionStatus === "suspended") {
    return { code: "SUBSCRIPTION_SUSPENDED", moduleLabel: mod?.label };
  }
  if (subscriptionStatus === "expired") {
    return { code: "SUBSCRIPTION_EXPIRED", moduleLabel: mod?.label };
  }
  if (expiryEnforced) {
    const todayIso = new Date().toISOString().slice(0, 10);
    const graceActive = Boolean(gracePeriodEndsOn && todayIso <= gracePeriodEndsOn);
    if (!graceActive) {
      if (subscriptionStatus === "trial" && trialEndsOn && todayIso > trialEndsOn) {
        return { code: "TRIAL_EXPIRED", moduleLabel: mod?.label };
      }
      if (subscriptionStatus === "active" && currentPeriodEnd && todayIso > currentPeriodEnd) {
        return { code: "SUBSCRIPTION_EXPIRED", moduleLabel: mod?.label };
      }
    }
  }
  if (mod) {
    if (planModules.length > 0 && !planModules.includes(mod.key)) {
      return { code: "PLAN_MODULE_NOT_INCLUDED", moduleLabel: mod.label };
    }
    if (disabledBySchool.includes(mod.key)) {
      return { code: "SCHOOL_MODULE_DISABLED", moduleLabel: mod.label };
    }
  }
  return { code: "ROLE_PERMISSION_DENIED", moduleLabel: mod?.label };
}

export function SubscriptionRestriction({
  code,
  route,
  planCode,
  moduleLabel,
  isOwner,
  onNavigate,
}: Props) {
  let title = "Access Restricted";
  let body = `Your current role does not have permission to access ${route}. Please contact your school administrator.`;

  if (code === "PLAN_MODULE_NOT_INCLUDED") {
    title = `${moduleLabel ?? "This Feature"} — Not Included in Your Plan`;
    body = `Your current ${planCode ? `${planCode} ` : ""}plan does not include ${
      moduleLabel ?? "this module"
    }. Upgrade your subscription to unlock it.`;
  } else if (code === "SCHOOL_MODULE_DISABLED") {
    title = "Module Disabled";
    body = `${moduleLabel ?? "This feature"} is included in your subscription but has been disabled by your school.`;
  } else if (code === "TRIAL_EXPIRED") {
    title = "Trial Expired";
    body = "Your school's trial has ended. Please contact TaleemOS or review your subscription.";
  } else if (code === "SUBSCRIPTION_EXPIRED") {
    title = "Subscription Expired";
    body = "Your school's subscription period has expired. Please review your subscription to continue.";
  } else if (code === "SUBSCRIPTION_SUSPENDED") {
    title = "Subscription Suspended";
    body = "Your school's subscription is currently suspended. Please contact your school administrator or TaleemOS support.";
  } else if (code === "SUBSCRIPTION_CANCELLED") {
    title = "Subscription Cancelled";
    body = "Your school's subscription has been cancelled. Existing records remain preserved.";
  } else if (code === "SUBSCRIPTION_UNASSIGNED") {
    title = "No Active Subscription";
    body = "No subscription plan is currently assigned to this school.";
  }

  const showSubButton =
    isOwner &&
    (code === "PLAN_MODULE_NOT_INCLUDED" ||
      code === "TRIAL_EXPIRED" ||
      code === "SUBSCRIPTION_EXPIRED");

  return (
    <Card className="mx-auto max-w-xl text-center space-y-4">
      <h2 className="text-xl font-bold text-ink">{title}</h2>
      <p className="text-sm text-ink-secondary">{body}</p>
      <div className="flex flex-wrap justify-center gap-2">
        {showSubButton ? (
          <Button onClick={() => onNavigate("/my-subscription")}>
            {code === "PLAN_MODULE_NOT_INCLUDED" ? "Compare Plans & Request Upgrade" : "View Subscription"}
          </Button>
        ) : null}
        <Button onClick={() => onNavigate("/choose-school")}>Back to Dashboard</Button>
      </div>
    </Card>
  );
}
