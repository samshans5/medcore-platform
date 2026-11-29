export type UserRole =
  | "PLATFORM_SUPERADMIN"
  | "HOSPITAL_ADMIN"
  | "BRANCH_MANAGER"
  | "DOCTOR"
  | "RECEPTIONIST"
  | "PATIENT";

export interface JwtClaims {
  sub: string;
  email: string;
  role: UserRole;
  tenant_id: string | null;
  branch_ids: string[];
  exp: number;
}

export interface Specialist {
  id: string;
  hospital: string;
  hospital_name: string;
  full_name: string;
  specialty_code: string;
  specialty_name: string;
  license_number: string;
  years_of_experience: number;
  consultation_fee: string;
}

export interface TimeSlot {
  id: string;
  hospital: string;
  branch: string;
  branch_name: string;
  specialist: string;
  specialist_name: string;
  start_at: string;
  end_at: string;
  status: "available" | "held" | "booked" | "blocked";
}

export interface Appointment {
  id: string;
  hospital: string;
  hospital_name: string;
  branch: string;
  branch_name: string;
  patient: string;
  patient_name: string;
  patient_email: string;
  specialist: string;
  specialist_name: string;
  specialty_name: string;
  slot: string;
  slot_start: string;
  slot_end: string;
  slot_status: string;
  status: "scheduled" | "checked_in" | "in_progress" | "completed" | "cancelled" | "no_show";
  chief_complaint: string;
  triage_session_id: string;
  consultation_fee: string;
  created_at: string;
}

export interface PaymentIntent {
  id: string;
  hospital: string;
  appointment: string;
  amount: string;
  currency: string;
  status: "requires_payment" | "processing" | "succeeded" | "failed" | "refunded";
  gateway_reference: string;
  client_secret: string;
}

export interface Invoice {
  id: string;
  invoice_number: string;
  appointment: string;
  subtotal: string;
  tax_amount: string;
  total_amount: string;
  currency: string;
  status: "pending_generation" | "issued" | "void";
  download_url: string | null;
}

export interface RagMatch {
  chunk_id: string;
  hospital_id: string;
  source_type: string;
  title: string;
  content: string;
  specialty_code: string | null;
  specialty_name: string | null;
  similarity: number;
}
