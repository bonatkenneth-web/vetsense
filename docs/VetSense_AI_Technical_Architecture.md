VetSense AI

*Technical Architecture **&** Build Plan | Version 1.0*

# 1. Recommended first architecture

For the first local build, avoid a complex cloud or mobile stack. Use Python and SQLite in Ubuntu WSL2. Build and test the knowledge database first, then a simple local interface, then camera upload and image quality checks. AI integration comes after reviewed content and test images are ready.

| **Layer** | **Prototype choice** | **Reason** |
| --- | --- | --- |
| Development OS | Ubuntu on WSL2 | Already installed; familiar learning environment. |
| Programming | Python 3 | Beginner-friendly and suitable for database and image processing. |
| Database | SQLite | Free, local, lightweight and adequate for a single-user prototype. |
| Image handling | Pillow / OpenCV later | Start with simple image metadata and quality checks; add heavier tools only if needed. |
| Prototype interface | Command line first; lightweight web UI later | Avoid burdening a 4 GB RAM laptop at the beginning. |
| Knowledge retrieval | Keyword search first; embeddings/RAG later | Make content traceable before adding complexity. |
| AI image model | Evaluate later using a controlled test set | Do not assume generic vision models are accurate enough for animal-health use. |
| Mobile app | After prototype validation | Choose Android framework based on tested workflows and device constraints. |

# 2. Logical flow

User → consent and image capture guidance → image quality check → visible-feature description → retrieve approved educational content → safe response with sources and uncertainty → save or discard observation.

# 3. Image pipeline requirements

1. Accept common image formats and enforce a safe file-size limit.

2. Check file type and reject unsupported or corrupted files.

3. Strip unnecessary metadata such as GPS location unless explicitly required and consented to.

4. Store images outside public web folders; use random internal identifiers rather than names in file paths.

5. Run basic checks for blur, lighting, resolution and whether the subject is sufficiently visible.

6. Allow crop/rotate/brightness/contrast adjustments while retaining the original separately where needed.

7. Never describe enhancement as revealing microscopic or otherwise invisible disease features.

8. Record model/version, processing steps, user consent and output for audit where AI is used.

# 4. Data and privacy safeguards

- Collect only information needed for the feature being used.

- Ask permission before uploading or retaining images.

- Make image retention optional and explain how long images are kept.

- Provide a way to delete saved images and observations.

- Do not use user images to train models without separate, explicit permission.

- Restrict staff/reviewer access and maintain an access log.

- Use secure transport and appropriate encryption for any server-side storage.

- Do not store passwords, API keys or secrets in source code.

# 5. AI response contract

Every image-assisted response should separate four things:

| **Section** | **What it may say** |
| --- | --- |
| Image quality | Whether the image is clear enough for a useful observation; request a retake if not. |
| Visible observations | Neutral descriptions of features actually visible in the image. |
| Educational context | Relevant information retrieved from approved, current knowledge-base entries. |
| Next step | General safe action, uncertainty statement and when to contact a registered veterinarian/authority. |

The model must not claim a confirmed disease, provide a numeric diagnostic confidence, prescribe medicine or dosage, or invent details not visible in the image.

# 6. Evaluation before any pilot

- Build a labelled image set with consent and veterinary oversight; include normal variation, poor-quality images and lookalike conditions.

- Have qualified reviewers independently annotate visible features and appropriate educational explanations.

- Measure image-quality rejection, missed visible features, unsupported claims, unsafe advice and appropriate abstention.

- Test across bird ages, breeds/types, lighting, phone cameras and farm settings.

- Do not launch image-based health interpretation if safety-critical errors remain unresolved.

# 7. Laptop-friendly build sequence

9. Check Python and SQLite versions in Ubuntu.

10. Create the project directory and virtual environment.

11. Create the SQLite database and run the schema.

12. Insert a few sample source and lesson records.

13. Write a small Python script to list and search approved lessons.

14. Add image upload and basic file validation.

15. Add image quality checks only after the database works.

16. Explore AI integration only after reviewed content and test images are available.

Hardware note: with 4 GB RAM, avoid running large local AI models or heavyweight development services. Use lightweight local tools and, if later needed, a carefully secured remote AI service.
