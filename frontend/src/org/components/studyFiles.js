// Keep source and generated filenames separate. Revoke each temporary URL
// after the browser has had time to consume it, including on mobile.
export function downloadLocal(data, name) {
  const link = document.createElement("a");
  const url = URL.createObjectURL(data);
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}

export function approvedReport(report) {
  return report?.feasible===true && !!report.token && !report.issues?.some(issue =>
    ["critical","error","blocked","blocking"].includes(issue.severity));
}
