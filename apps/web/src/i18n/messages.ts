export type SupportedLocale = "en" | "ur";

export interface PortalMessages {
  familyPortalTitle: string;
  familyPortalSubtitle: string;
  languageLabel: string;
  redeemTitle: string;
  redeemPlaceholder: string;
  redeemButton: string;
  redeemingButton: string;
  childrenHeading: string;
  loadingChildren: string;
  noChildren: string;
  selectChildPrompt: string;
  loadingChildDetail: string;
  accessDeniedChild: string;
  admissionLabel: string;
  sectionLabel: string;
  rollNoLabel: string;
  relationshipLabel: string;
  permissionsHeading: string;
  attendanceRight: string;
  academicsRight: string;
  feesRight: string;
  pickupRight: string;
  allowed: string;
  restricted: string;
  authorized: string;
  notAuthorized: string;
  attendancePanelTitle: string;
  attendanceEmptyTitle: string;
  attendanceEmptyBody: string;
  attendanceRestricted: string;
  academicsPanelTitle: string;
  academicsEmptyBody: string;
  contactLabel: string;
}

export const PORTAL_MESSAGES: Record<SupportedLocale, PortalMessages> = {
  en: {
    familyPortalTitle: "Family Portal",
    familyPortalSubtitle:
      "Switch between your verified children across participating schools and review attendance, school notices, and permissions.",
    languageLabel: "Language",
    redeemTitle: "Redeem Guardian Invitation",
    redeemPlaceholder: "Paste single-use invite token...",
    redeemButton: "Redeem Invite",
    redeemingButton: "Redeeming...",
    childrenHeading: "Verified Children",
    loadingChildren: "Loading verified children...",
    noChildren:
      "No verified child links yet. Redeem a school invitation or wait for office verification.",
    selectChildPrompt: "Select a verified child to view their dashboard.",
    loadingChildDetail: "Loading child dashboard...",
    accessDeniedChild: "Access denied for this child.",
    admissionLabel: "Admission #",
    sectionLabel: "Class / Section",
    rollNoLabel: "Roll #",
    relationshipLabel: "Relationship",
    permissionsHeading: "Verified Access & Authority",
    attendanceRight: "Attendance",
    academicsRight: "Academics",
    feesRight: "Fees",
    pickupRight: "Pickup Authority",
    allowed: "Allowed",
    restricted: "Restricted",
    authorized: "Authorized",
    notAuthorized: "Not Authorized",
    attendancePanelTitle: "Daily Attendance",
    attendanceEmptyTitle: "No sessions recorded yet",
    attendanceEmptyBody:
      "Daily attendance registers for this term will appear here as soon as your child's teacher submits them.",
    attendanceRestricted: "Attendance viewing is not enabled for this guardian link.",
    academicsPanelTitle: "Homework & Published Results",
    academicsEmptyBody:
      "Today's homework and published exam results will appear here when enabled by the school.",
    contactLabel: "School Contact",
  },
  ur: {
    familyPortalTitle: "فیملی پورٹل",
    familyPortalSubtitle:
      "شریک اسکولوں میں اپنے تصدیق شدہ بچوں کے درمیان سوئچ کریں اور حاضری، اسکول اطلاعات اور اجازتیں دیکھیں۔",
    languageLabel: "زبان",
    redeemTitle: "سرپرست دعوت نامہ فعال کریں",
    redeemPlaceholder: "یک بار استعمال ہونے والا دعوتی ٹوکن درج کریں...",
    redeemButton: "ٹوکن فعال کریں",
    redeemingButton: "فعال ہو رہا ہے...",
    childrenHeading: "تصدیق شدہ بچے",
    loadingChildren: "تصدیق شدہ بچوں کی معلومات لوڈ ہو رہی ہیں...",
    noChildren:
      "ابھی تک کوئی تصدیق شدہ لنک موجود نہیں۔ اسکول کا دعوت نامہ فعال کریں یا دفتر کی تصدیق کا انتظار کریں۔",
    selectChildPrompt: "ڈیش بورڈ دیکھنے کے لیے کسی تصدیق شدہ بچے کا انتخاب کریں۔",
    loadingChildDetail: "بچے کا ڈیش بورڈ لوڈ ہو رہا ہے...",
    accessDeniedChild: "اس بچے تک رسائی کی اجازت نہیں ہے۔",
    admissionLabel: "داخلہ نمبر",
    sectionLabel: "کلاس / سیکشن",
    rollNoLabel: "رول نمبر",
    relationshipLabel: "رشتہ",
    permissionsHeading: "تصدیق شدہ رسائی اور اختیارات",
    attendanceRight: "حاضری",
    academicsRight: "تعلیمی ریکارڈ",
    feesRight: "فیس",
    pickupRight: "پک اپ اجازت",
    allowed: "اجازت ہے",
    restricted: "محدود",
    authorized: "مجاز",
    notAuthorized: "غیر مجاز",
    attendancePanelTitle: "روزانہ حاضری",
    attendanceEmptyTitle: "ابھی تک کوئی حاضری درج نہیں ہوئی",
    attendanceEmptyBody:
      "اس تعلیمی مدت کے روزانہ حاضری رجسٹر استاد کے جمع کرانے کے فوراً بعد یہاں ظاہر ہوں گے۔",
    attendanceRestricted: "اس سرپرست لنک کے لیے حاضری دیکھنے کی اجازت فعال نہیں ہے۔",
    academicsPanelTitle: "ہوم ورک اور شائع شدہ نتائج",
    academicsEmptyBody:
      "اسکول کی جانب سے فعال کیے جانے پر آج کا ہوم ورک اور شائع شدہ امتحانی نتائج یہاں ظاہر ہوں گے۔",
    contactLabel: "اسکول رابطہ",
  },
};
