import type { Schedule } from "./api";

export function clock(minutes: number): string {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}`;
}

/** Minut u danu kad slot počinje. */
export function slotMinute(schedule: Pick<Schedule, "first_slot_start" | "slot_minutes">, slot: number): number {
  const [hours, minutes] = schedule.first_slot_start.split(":").map(Number);
  return hours * 60 + minutes + slot * schedule.slot_minutes;
}
