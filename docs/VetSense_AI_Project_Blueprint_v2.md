VetSense AI

*Project Blueprint **&** Product Requirements | Version 2.0 | 30 December 2026*

# 1. Project overview

VetSense AI is a proposed AI-assisted animal-health learning and visual observation platform. It will begin with poultry in Nigeria. A user will be able to capture or upload an image of a bird or a relevant sample. The system will help describe visible features, highlight image-quality limitations, compare observations with a professionally reviewed knowledge base, and provide educational information and appropriate next steps.

The long-term ambition is to develop a trusted animal-health technology platform. The first release must remain a carefully bounded educational and observation-support product, not an autonomous veterinary diagnostic or treatment service.

# 2. The problem

Poultry farmers may have difficulty recognising changes in birds, finding reliable explanations, and knowing when to seek veterinary help. General online information can be inconsistent, difficult to understand or unsuitable for local conditions. VetSense AI aims to make reviewed information easier to access and to support more systematic observation.

# 3. Product vision and value

- Make trustworthy poultry-health education easier to access.

- Help users capture clearer images and notice visible features they may otherwise overlook.

- Explain what the system can and cannot infer from an image.

- Connect observations to reviewed educational content and credible references.

- Encourage timely contact with a registered veterinarian or relevant animal-health authority when warranted.

# 4. Intended users

- Small, medium and commercial poultry farmers in Nigeria.

- Poultry keepers and farm workers who need accessible learning resources.

- Later phases may support animal owners and veterinary professionals, subject to separate requirements and validation.

# 5. Initial scope: poultry

- Broilers, layers, day-old chicks and local chickens.

- English first; Hausa, Yoruba, Igbo and Nigerian Pidgin may follow after content and safety review.

- Android-first product direction; a lightweight prototype will be built before mobile packaging.

- Offline access to approved learning materials is a goal. AI image analysis may require an internet connection in early versions.

# 6. Core user journey

1. User selects the bird category and the type of image/sample they are capturing.

2. App gives simple capture guidance: lighting, focus, distance, angle, clean background and safe handling.

3. User takes or uploads an image and confirms that it is suitable to submit.

4. System checks basic image quality and may request another image if it is blurred, dark, obstructed or too distant.

5. AI describes only visible features it can support from the image. It distinguishes observation from interpretation.

6. System retrieves relevant, approved poultry-health education and explains possible areas of concern without declaring a diagnosis.

7. Where red flags or uncertainty exist, the system advises contacting a registered veterinarian or relevant animal-health authority.

8. User can save the observation and relevant learning material, with privacy controls.

# 7. Main product components

| **Component** | **Purpose** | **MVP boundary** |
| --- | --- | --- |
| Camera and image capture | Capture bird or sample images with useful framing and quality. | Phone camera/upload; capture guidance; basic blur/brightness checks if feasible. |
| Image enhancement | Improve usability through crop, rotate, brightness and contrast adjustments. | Enhancement must not invent details or be presented as revealing invisible pathology. |
| Visual observation assistant | Describe visible features and flag uncertainty. | Descriptive assistance only; no confirmed disease diagnosis. |
| Verified knowledge base | Store reviewed educational content and sources. | Only approved, current content is eligible for AI retrieval. |
| AI education assistant | Explain observations using retrieved material and citations. | Must abstain when evidence is insufficient; no medication or dosing advice. |
| Learning library | Articles, checklists, illustrations and quizzes. | Start with a small set of poultry topics. |
| Observation history | Allow users to revisit their own saved observations. | Private by default; clear consent and deletion controls. |

# 8. Safety, professional and regulatory boundaries

- An image may show a feature, but it does not by itself confirm a disease. Many conditions have overlapping signs and may require physical examination, laboratory testing or flock-level context.

- Do not label a bird as having a disease based only on an image. Use language such as 'visible observation', 'may be associated with', and 'needs veterinary assessment'.

- Do not provide personalised prescriptions, drug choices, dosages, treatment plans or vaccine schedules in the MVP.

- Do not use the educational label to disguise diagnosis or treatment services. The actual product behaviour and marketing must remain within the permitted scope.

- Content about suspected serious or contagious diseases must prioritise isolation/biosecurity precautions that are safe to communicate and prompt contact with a registered veterinarian and relevant authorities.

- Clinical content and escalation rules require review by a registered veterinarian. Obtain Nigerian legal/regulatory advice before public launch and before adding clinical decision support.

- Obtain user consent before image upload. Minimise personal data, protect stored images, define retention periods, and do not reuse images for model training without separate informed consent.

# 9. MVP features and exclusions

## Included in the first prototype

- Poultry-focused educational knowledge base.

- Image upload/capture workflow mock-up or simple prototype.

- Image quality guidance and basic image handling.

- AI-generated plain-language descriptions only when supported by the image and approved reference content.

- Educational articles on biosecurity, brooding and selected disease topics.

- Source citations, content review status and basic observation records.

## Not included in the first prototype

- Autonomous disease diagnosis or a disease probability score.

- Medication, dosage, treatment or personalised vaccination recommendations.

- Laboratory sample interpretation or claims about microscopic/invisible features from ordinary photos.

- Emergency triage replacing a veterinarian.

- Automated flock surveillance, wearables, thermal imaging or specialist optical hardware.

- Full offline AI image analysis; offline articles and checklists may be supported first.

# 10. Initial content plan

| **Priority** | **Topic** | **Purpose** |
| --- | --- | --- |
| 1 | Poultry biosecurity | Foundational prevention and farm hygiene education. |
| 2 | Brooding and day-old chick management | Practical early-life management education. |
| 3 | Newcastle disease | Disease awareness, prevention education and escalation guidance. |
| 4 | Gumboro / infectious bursal disease | Reviewed disease education. |
| 5 | Coccidiosis | General awareness and prevention education. |
| 6 | Avian influenza | Serious disease awareness and official reporting/escalation guidance. |

This is a starter content sequence, not a ranking of disease prevalence. A veterinarian should validate topic priorities for the intended Nigerian users.

# 11. Technical direction

- Development environment: Windows 11 with Ubuntu on WSL2.

- Keep the first build lightweight for a laptop with 4 GB RAM.

- Database: SQLite for the prototype; consider PostgreSQL only when multi-user/server requirements justify it.

- Language: Python for database setup and early backend experiments.

- AI: begin with a controlled retrieval approach over approved content; add image-model evaluation only after the data and safety workflow are ready.

- Mobile: Android-first is the intended product direction, but build and test the smallest working prototype before choosing a mobile framework.

- Security: least-privilege access, secure secrets handling, encryption in transit and at rest where applicable, backups, audit logs and data deletion.

# 12. Success criteria for the first prototype

- A working local SQLite database with source and review tracking.

- At least three complete educational articles with references and veterinary review status clearly recorded.

- A demonstrable image capture/upload flow that rejects or flags poor-quality images.

- The system can describe a limited set of visible image features without claiming a diagnosis.

- Every generated educational answer can be traced to approved knowledge-base entries, or the system clearly says it cannot answer.

- Users can understand when and how to seek professional help.

# 13. Development phases

| **Phase** | **Deliverable** | **Gate to proceed** |
| --- | --- | --- |
| 0. Foundation | Confirm product scope, roles, reviewer plan, legal questions and data policy. | Scope and safety boundaries agreed. |
| 1. Local database | SQLite schema, source register, content templates and sample records. | Database tested; draft vs approved content enforced. |
| 2. Learning prototype | Searchable poultry lessons and basic quizzes. | Content review process works. |
| 3. Camera prototype | Capture/upload, capture guidance and image quality checks. | Tested on varied real phone images; consent and storage safeguards. |
| 4. AI observation prototype | Limited visual descriptions plus retrieval from approved knowledge. | Veterinary review, evaluation dataset and safety testing passed. |
| 5. Pilot | Small controlled user pilot with feedback and incident process. | Legal review, security review and clear support/escalation process. |
| 6. Expansion | More poultry topics, languages, offline features and other species. | Separate evidence, review and validation for each new scope. |

# 14. Roles and collaboration

| **Role** | **Likely contribution** |
| --- | --- |
| Founder / animal-health lead | Domain context, farmer needs, content research coordination, user testing and product decisions. |
| Technical partner | Architecture, database, software development, image pipeline, AI integration, cybersecurity and deployment. |
| Registered veterinary reviewer | Review clinical statements, visual-observation boundaries, escalation language and updates. |
| Pilot users | Test usability and report confusing or unsafe outputs. |

# 15. Open decisions

- Who will research and draft the first educational articles: founder, AI-assisted collaboration, or a combination?

- When and how will a registered veterinary reviewer be engaged?

- What image types are in the initial scope: whole bird, close-up body parts, droppings, feed/water, housing, or selected combinations?

- Will images be stored by default, stored only when users choose, or processed and deleted after analysis?

- What Nigerian regulatory and data-protection advice is required before pilot or launch?

# 16. Working principle

Build trust before breadth. Start with a small, carefully reviewed poultry product. Treat the camera as an observation aid, the knowledge base as the source of truth, and AI as an assistant that must communicate uncertainty.

Document status: Working blueprint. Not a clinical protocol, regulatory approval or claim of diagnostic performance.
