# Supabase Storage Setup for B5

## Prerequisites

You need to create a Supabase Storage bucket before using B5 upload features.

## Quick Setup (Dashboard)

1. **Open your Supabase project dashboard**
   - Go to https://app.supabase.com
   - Select your project

2. **Navigate to Storage**
   - Click **Storage** in left sidebar
   - Click **New bucket** button

3. **Create the bucket**
   - **Name**: `letters`
   - **Public**: No (uncheck - we'll use signed URLs)
   - **File size limit**: 5MB (5242880 bytes)
   - **Allowed MIME types**:
     - `application/pdf`
     - `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
     - `text/plain`
   - Click **Create bucket**

4. **Set up RLS policies** (Optional - for direct uploads)
   - Go to **Storage** → **Policies**
   - Select the `letters` bucket
   - Add policies using the SQL below

## SQL Setup (Alternative)

If you prefer SQL, run this in the Supabase SQL Editor:

```sql
-- Create the bucket
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'letters',
    'letters',
    false,
    5242880,
    ARRAY[
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'text/plain'
    ]
)
ON CONFLICT (id) DO NOTHING;

-- RLS Policies
CREATE POLICY "Users can upload to their own folder"
ON storage.objects FOR INSERT TO authenticated
WITH CHECK (
    bucket_id = 'letters' AND
    (storage.foldername(name))[1] = auth.uid()::text
);

CREATE POLICY "Users can read their own files"
ON storage.objects FOR SELECT TO authenticated
USING (
    bucket_id = 'letters' AND
    (storage.foldername(name))[1] = auth.uid()::text
);

CREATE POLICY "Users can delete their own files"
ON storage.objects FOR DELETE TO authenticated
USING (
    bucket_id = 'letters' AND
    (storage.foldername(name))[1] = auth.uid()::text
);
```

## Configuration

### Default Bucket Name

The default bucket name is `letters` (defined in `backend/app/workers/ingest_worker.py`).

### Custom Bucket Name

To use a different bucket name, set the environment variable:

```bash
export STORAGE_BUCKET=your-bucket-name
```

Or in `.env`:
```
STORAGE_BUCKET=your-bucket-name
```

## Folder Structure

Files are organized by user ID:

```
letters/
├── {user_id_1}/
│   ├── resume.pdf
│   ├── cover_letter.docx
│   └── motivation.txt
├── {user_id_2}/
│   ├── cv.pdf
│   └── letter.docx
...
```

This structure enables Row-Level Security (RLS) where users can only access their own files.

## Testing the Setup

After creating the bucket, test with:

```bash
# 1. Get a JWT token
./backend/scripts/get_jwt_token.sh

# 2. Test upload registration (doesn't upload file, just registers metadata)
curl -X POST http://localhost:8002/api/upload/register \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "file_name": "test.pdf",
    "storage_path": "USER_ID/test.pdf",
    "mime": "application/pdf",
    "size_bytes": 1024
  }'
```

## Troubleshooting

### "Bucket not found"
- The bucket hasn't been created yet
- Follow the Quick Setup steps above

### "Access denied" or 403 errors
- Check RLS policies are set up correctly
- Verify the JWT token is valid
- Ensure the file path starts with the user's ID

### "File too large"
- Check the bucket's file size limit (should be 5MB)
- Check `config.yaml` `uploads.max_upload_mb` (should be 5)

## Security Notes

- Bucket is **private** (not publicly accessible)
- Files require **signed URLs** to download
- **RLS policies** ensure users can only access their own files
- File paths **must** start with user ID: `{user_id}/{filename}`
- Path traversal attacks are prevented at the API level

## Next Steps

After setting up the bucket:

1. ✅ Create the `letters` bucket in Supabase
2. ✅ Set up RLS policies (optional)
3. Test upload registration endpoint
4. Upload actual files to Supabase Storage (frontend)
5. Start the ingestion worker to process uploaded files

---

For more details, see:
- `B5_MANUAL_TESTING.md` - Manual testing guide
- `TESTING_NOW.md` - Quick testing guide
- `B5_FINAL_STATUS.md` - Implementation status
