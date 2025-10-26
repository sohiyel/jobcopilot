# Supabase Setup Guide for JobCopilot

## 1. Create a Supabase Project

1. Go to https://supabase.com
2. Sign in or create an account
3. Click "New Project"
4. Fill in:
   - **Name**: JobCopilot (or any name you prefer)
   - **Database Password**: Choose a strong password
   - **Region**: Select closest to you
5. Wait for the project to be created (~2 minutes)

## 2. Get Your Credentials

1. Go to **Project Settings** (gear icon in sidebar)
2. Click **API** in the left menu
3. Copy the following values to your root `.env` file:
   ```bash
   VITE_SUPABASE_URL=https://your-project-id.supabase.co
   VITE_SUPABASE_ANON_KEY=your-anon-key-here
   ```

## 3. Disable Email Confirmation (For Development)

By default, Supabase requires email confirmation for new users. For easier development:

1. Go to **Authentication** → **Providers** in the Supabase dashboard
2. Click on **Email** provider
3. Scroll down to **"Email Confirmations"**
4. **Disable** the toggle for "Enable email confirmations"
5. Click **Save**

**Note**: Re-enable this in production!

## 4. Create Storage Bucket

1. Go to **Storage** in the Supabase dashboard
2. Click **Create a new bucket**
3. Settings:
   - **Name**: `letters`
   - **Public bucket**: No (keep it private)
   - Click **Create bucket**

## 5. Set Storage Policies (RLS)

The `letters` bucket needs Row Level Security policies to ensure users can only access their own files:

### Policy 1: Allow authenticated users to upload their own files

```sql
-- Go to Storage → letters bucket → Policies → New Policy

CREATE POLICY "Users can upload their own files"
ON storage.objects FOR INSERT
TO authenticated
WITH CHECK (bucket_id = 'letters' AND (storage.foldername(name))[1] = auth.uid()::text);
```

### Policy 2: Allow authenticated users to read their own files

```sql
CREATE POLICY "Users can read their own files"
ON storage.objects FOR SELECT
TO authenticated
USING (bucket_id = 'letters' AND (storage.foldername(name))[1] = auth.uid()::text);
```

### Worker Security Note

**Q: How does the ingestion worker access files?**

The worker uses the **service role key** which bypasses RLS policies. However, we maintain security through **defense-in-depth**:

1. **Path Validation**: Worker validates that file paths match the document's user_id before downloading
2. **Audit Logging**: All file accesses are logged with user context
3. **Storage Convention**: Files must follow the pattern `{user_id}/{timestamp}-{filename}`

See [storage-worker-policy.sql](storage-worker-policy.sql) for detailed security architecture.

## 6. Test the Setup

1. Restart your frontend: `make down && make up`
2. Try to sign up with a test email
3. You should be logged in immediately (no email confirmation needed)

## Troubleshooting

### "Missing Supabase environment variables" error
- Make sure you've added the credentials to the **root** `.env` file (not `frontend/.env`)
- Restart the containers: `make down && make up`

### "Email not confirmed" error
- Follow Step 3 to disable email confirmations in development

### 400 Bad Request on sign-up
- This usually means email confirmation is required but not disabled
- Follow Step 3 above

## Production Considerations

Before deploying to production:

1. **Re-enable email confirmations** in Supabase Authentication settings
2. Set up proper **email templates** in Supabase
3. Configure a **custom SMTP provider** (optional but recommended)
4. Review and tighten **Storage policies** for production use
