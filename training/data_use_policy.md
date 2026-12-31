# VetSense data-use policy and eligibility classes

This register tracks permissions separately for each source. It is an evidence
log and engineering gate, not legal advice or a substitute for permission from
the rightsholder. Public access is never treated as training permission.

## Rights recorded per source

The registry records these separate decisions:

1. Access/download.
2. Internal research use.
3. Machine-learning training.
4. Validation and testing.
5. Commercial use of a trained model.
6. Redistribution or publication of original material.
7. Distribution of trained model weights.

Each field uses `permitted`, `permitted_with_conditions`, `permission_required`,
`not_permitted`, `unclear`, or `not_applicable`. The notes field must name the
conditions and evidence URL. Model-weight distribution is reviewed separately
because the weight file may raise rights questions even when source access or
training is allowed. No blanket rule says model weights are exempt from source
licences.

## Eligibility classes

- **A — Training and commercial use permitted.** Evidence supports training
  and commercial use of resulting models. Any attribution or other stated
  conditions still apply.
- **B — Training permitted with restrictions.** Training is supported, but
  conditions or downstream rights remain, such as attribution, source-specific
  restrictions, or a separate model-weight decision.
- **C — Research and evaluation only.** The evidence supports only limited
  non-commercial research/validation use and not commercial model development.
- **D — Permission required.** The source may be usable after obtaining
  permission or satisfying a documented access route.
- **E — Prohibited or unclear.** Do not use until the conflict or rights gap is
  resolved. E also covers sources for which the current record does not support
  a safe use decision.

Eligibility class and operational dataset readiness are separate. A B source
can still be blocked from local manifest generation until the files, labels,
attribution, privacy/consent, and leakage-safe group metadata are audited.

## Preliminary legal review notes

The Nigerian Copyright Act 2022 gives a fair-dealing exception for purposes
including non-commercial research and private study. It calls for a
case-specific assessment of purpose/character, work type, amount used, and
market effect. It does not state a blanket AI-training or commercial-training
exception in the reviewed text. Whether temporary or retained copies for a
particular ML pipeline qualify needs Nigerian counsel review. Do not assume a
research exception authorizes commercial use or source/weight distribution.

EU law has a research-organisation/cultural-heritage-institution TDM exception
for lawfully accessible material and a broader TDM provision subject to
rightsholder reservation. Whether either applies depends on the actor,
territory, access terms, reservation, and activity. US fair use is a
fact-specific four-factor assessment; commercial purpose and market effects
matter, and the Copyright Office describes the doctrine as case-by-case. These
frameworks may matter when material, training, hosting, or model distribution
has a connection to those jurisdictions. The registry does not select a
governing law for a source.

The current Mendeley and Zenodo records list CC BY 4.0. That licence permits
reproduction and adaptation/share subject to conditions for material the
licensor has authority to license. It does not grant third-party privacy,
publicity, or other rights, and dataset-specific notices and source authority
still need confirmation. Whether a particular trained weight file is Adapted
Material is unresolved here, so weight distribution is recorded as `unclear`
and requires legal review. These records are class B provisionally; they are
still operationally blocked until the actual files and provenance are checked.

## Current source decisions

`training/dataset_sources.csv` and `registries/knowledge_sources.csv` are the
source of truth for per-use statuses. At this review:

- Mendeley Nigeria droppings and two Zenodo CC BY droppings records are class
  B with conditions; none is approved for manifests yet.
- Kaggle and Roboflow candidates are class E because licensing/upstream rights
  are unresolved.
- Evet-Africa is class E: a repository AGPL label does not establish rights to
  underlying images or settle commercial use/weight distribution.
- The knowledge registry classifies sources individually. Publisher and
  institutional content is not copied into the project by listing the source.
  PubMed and Google Scholar are discovery platforms, not blanket licences for
  linked articles. Elsevier TDM is recorded as class C only for its conditional
  institutional/API non-commercial research route; it does not establish
  commercial model rights.

No source material is redistributed by VetSense through this registry. Keep
restricted originals in a private, access-controlled location, preserve the
source record and licence evidence, and do not place them in public repository
artifacts, manifests, notebooks, or model cards unless the relevant rights
permit that publication.

## Legal sources consulted

- [Nigeria Copyright Act 2022, Nigerian Copyright Commission PDF](https://www.copyright.gov.ng/CopyrightAct/CopyrightAct2023FinalPublication1.pdf), especially sections 9–13 and 20.
- [EU Directive 2019/790, Articles 3–4 (EUR-Lex)](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32019L0790).
- [US Copyright Office, AI and Copyright](https://www.copyright.gov/ai/) and its [Part 3 training report](https://www.copyright.gov/ai/Copyright-and-Artificial-Intelligence-Part-3-Generative-AI-Training-Report-Pre-Publication-Version.pdf).
- [Creative Commons Attribution 4.0 legal code](https://creativecommons.org/licenses/by/4.0/legalcode).
- [Elsevier TDM policy](https://www.elsevier.com/about/policies-and-standards/text-and-data-mining).

This is a preliminary engineering record. Get legal advice before relying on
an exception, commercialising a model, or distributing weights trained on
copyrighted material.
