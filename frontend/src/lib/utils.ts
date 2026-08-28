import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatClock(minute: number): string {
  const hours = Math.floor(minute / 60) % 24;
  const minutes = minute % 60;
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}`;
}

export function formatPct(value: number, digits = 1): string {
  return `${value.toFixed(digits)}%`;
}

export function formatUsd(value: number): string {
  const sign = value >= 0 ? "+" : "−";
  return `${sign}$${Math.abs(Math.round(value)).toLocaleString("en-US")}`;
}

export function zoneCode(zoneId: string): string {
  const match = zoneId.match(/zone-([a-z])/i);
  return match ? match[1].toUpperCase() : zoneId;
}

export function statusLabel(status: string): string {
  switch (status) {
    case "normal":
      return "Normal";
    case "monitoring":
      return "Monitoring";
    case "disruption_detected":
      return "Disruption detected";
    case "reoptimizing":
      return "Re-optimizing";
    default:
      return status;
  }
}
