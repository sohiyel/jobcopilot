-- Create Supabase Storage bucket for document uploads
-- Run this in Supabase SQL Editor

-- Create the bucket
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'letters',
    'letters',
    false,  -- private bucket (files require signed URLs)
    5242880,  -- 5MB limit (matches config.yaml max_upload_mb)
    ARRAY[
        'application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'text/plain'
    ]
)
ON CONFLICT (id) DO NOTHING;

-- Create RLS policy to allow authenticated users to upload to their own folder
CREATE POLICY "Users can upload to their own folder"
ON storage.objects
FOR INSERT
TO authenticated
WITH CHECK (
    bucket_id = 'letters' AND
    (storage.foldername(name))[1] = auth.uid()::text
);

-- Create RLS policy to allow authenticated users to read their own files
CREATE POLICY "Users can read their own files"
ON storage.objects
FOR SELECT
TO authenticated
USING (
    bucket_id = 'letters' AND
    (storage.foldername(name))[1] = auth.uid()::text
);

-- Create RLS policy to allow authenticated users to delete their own files
CREATE POLICY "Users can delete their own files"
ON storage.objects
FOR DELETE
TO authenticated
USING (
    bucket_id = 'letters' AND
    (storage.foldername(name))[1] = auth.uid()::text
);

-- Enable RLS on storage.objects (should already be enabled)
ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY;
