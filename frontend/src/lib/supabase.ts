import { createClient } from "@supabase/supabase-js";
import { config } from "./config";

const { url: supabaseUrl, anonKey: supabaseAnonKey } = config.supabase;

if (!supabaseUrl || !supabaseAnonKey) {
  throw new Error(
    "Missing Supabase environment variables. Please set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY."
  );
}

export const supabase = createClient(supabaseUrl, supabaseAnonKey);
