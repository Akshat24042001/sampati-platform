import { known } from "@/lib/i18n";

/** The items every site starts with are named in the screen language. An item people added or renamed keeps its name. */
export const itemName = (name: string): string => known(`ppe.builtIn.${name}`) ?? name;
