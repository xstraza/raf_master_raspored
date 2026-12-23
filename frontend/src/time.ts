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

/**
 * Oznaka slota na osi mreže: pun sat, na primer "09:00" za slot koji počinje u 09:15.
 * Nastava počinje petnaest minuta posle punog sata, a osa se lakše čita bez toga.
 * Vreme samog časa se i dalje prikazuje tačno.
 */
export function slotLabel(schedule: Pick<Schedule, "first_slot_start" | "slot_minutes">, slot: number): string {
  const pastTheHour = slotMinute(schedule, 0) % 60;
  return clock(slotMinute(schedule, slot) - pastTheHour);
}
