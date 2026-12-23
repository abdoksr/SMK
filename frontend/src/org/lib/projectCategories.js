// Reuse the project's original classification, including studios without Drive.
export const projectCategories = [
  ["r2", "Logement R+2", "Three-storey housing"], ["interieur", "Aménagement intérieur", "Interior design"],
  ["villa", "Villa", "Villa"], ["consultation", "Consultation", "Consultation"],
  ["prive", "Marché privé", "Private contract"], ["sport", "Salle de sport", "Gym"],
  ["urbanisme", "Urbanisme", "Urban planning"], ["autre", "Autres projets", "Other projects"],
];

export function categoryKey(project) {
  return project.drive_category || ({ architecture_interieure: "interieur", urbanisme: "urbanisme" }[project.type] || "autre");
}

export function categoryLabel(project, lang) {
  return projectCategories.find(([key]) => key === categoryKey(project))?.[lang === "fr" ? 1 : 2];
}
