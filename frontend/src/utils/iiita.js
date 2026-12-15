// Helpers to auto-detect IIIT Allahabad branch and admission year from roll-number emails.

const PREFIX_TO_BRANCH = {
  iit: "IT",
  iib: "IT-BI",
  iec: "ECE",
  imb: "IT-BI",
  ics: "CS",
  icb: "CS-AI",
};

export function parseIiitaEmail(email) {
  const local = (email || "").trim().toLowerCase().split("@")[0];
  const match = local.match(/^([a-z]{2,4})(20\d{2})\d*$/);
  if (!match) return { branch: "", admissionYear: "" };
  const branch = PREFIX_TO_BRANCH[match[1]] || "";
  const year = Number(match[2]);
  if (year < 2000 || year > 2100) return { branch, admissionYear: "" };
  return { branch, admissionYear: String(year) };
}

export function formatAcademicYear(yearNum) {
  if (!yearNum) return "—";
  const labels = { 1: "1st Year", 2: "2nd Year", 3: "3rd Year", 4: "4th Year" };
  return labels[yearNum] || `${yearNum}th Year`;
}
