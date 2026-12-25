import type { Recording } from "@/lib/recording";
import data from "./recording.json";

/** The recorded meeting for visitors without an access code, or null until there is one. */
export const recording = data as unknown as Recording | null;
