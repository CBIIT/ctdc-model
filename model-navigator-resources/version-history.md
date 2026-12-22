## Release Notes - Clinical and Translational Data Commons (CTDC)

# Data Model version 5.0.0
* **Breaking change**: Every participant must now be linked to a consent group. `participant.tsv` must include `consent_group.consent_group_id` on every row, pointing to a consent group in the same submission or one already loaded for the study. A study's first submission must therefore include `consent_group.tsv`.
* **Breaking change**: `meddra_disease_code` now accepts text validated against caDSR CDE 4723846 v1 instead of any integer. Every code already in CTDC is in the list; what changes is the data type.
* **Breaking change**: The following properties now validate against the permissible values of their caDSR CDE instead of accepting free text, and some values already in CTDC do not match. Resubmitted data must use the CDE's values.
  * `diagnosis.snomed_disease_term` (CDE 16459567 v1): 4 values are not in the list, for example `Non-Small Cell Lung Carcinoma`.
  * `therapy.therapy_dose_units` (CDE 2321160 v4): 8 cell and PFU dose units are not in the list, for example `10^6 Cells`.
  * `file.data_file_format` (CDE 11416926 v2), `demographic.ethnicity` (CDE 2192217 v2), and `demographic.highest_level_of_education` (CDE 2681552 v1): values differ from the list only in capitalization, for example `zip` and `Not Reported`.
  * `image_collection.image_type_included` (CDE 12137353 v2): some list items carry extra spaces, for example ` MR `.
* **Breaking change**: `ctep_disease_term` now validates against CRDC EDP CRDC0010 version 2, as intended in 4.10.0. In 4.10.0 the caDSR CDE in its `Term:` (16464896, 20 values) took precedence over the EDP; that `Term:` is removed.
* The following 50 properties now validate against the permissible values of their caDSR CDE instead of accepting free text. Every value already in CTDC is in the new list, or the property holds no data yet. `ecog_ps` and `karnofsky` previously accepted any integer.
  * `cohort`: `cohort_dose_uom`
  * `demographic`: `ecog_ps`, `karnofsky`, `sex`
  * `diagnosis`: `diagnosis_classification_system`, `disease_staging_system`, `m_category`, `n_category`, `stage_of_disease`, `t_category`, `tumor_figo_stage`, `tumor_grade`, `tumor_r_iss_stage`
  * `exposure`: `carcinogen_exposure`, `environmental_exposure_type`
  * `file`: `data_file_checksum_type`, `data_file_compression_status`
  * `next_generation_sequencing_assay`: `tabula_sapiens_reference`
  * `participant`: `biomarker_results_available`, `histology_images_available`, `radiology_images_available`, `radiology_report_available`
  * `participant_status`: `off_study`, `off_study_reason`, `primary_cause_of_death`, `survival_status`
  * `radiotherapy`: `best_response_to_radiotherapy`, `radiation_administered_units`, `radiation_extent`, `response_system_property`, `total_radiation_administered_units`, `total_radiation_dose_units`
  * `specimen`: `assessment_timepoint`, `pbmc_recovery`, `quality_of_specimen`, `specimen_category`, `specimen_preservation_method`, `tissue_category`
  * `study`: `study_biobank`, `study_type`
  * `surgery`: `surgical_procedure_therapeutic`
  * `therapy`: `best_response_to_therapy`, `current_response_to_therapy`, `dose_changes_delays`, `off_treatment`, `off_treatment_reason`, `planned_dose_units`, `therapy_category`, `therapy_frequency`, `therapy_type`
* Each value in the list properties `race`, `study_age_group`, `grant_or_affiliated_network`, and `collection_access` now validates against the permissible values of the property's caDSR CDE instead of accepting free text. Every value already in CTDC is in the new list, or the property holds no data yet.
* `assay_category` now validates against caDSR CDE 17137242 v1 (Assay Type Category) instead of accepting free text, and accepts the standard caDSR null values. No assay data has been submitted to CTDC.
* `assay_type` now validates against caDSR CDE 17900142 v1 (Assay Type), which replaces CDE 7789196 v2, and accepts the standard caDSR null values. Commercial product names are no longer assay types; they go in `assay_name`. No assay data has been submitted to CTDC.
* Adds the optional property `assay_name` to the `assay` node, validated against caDSR CDE 17910869 v1 (Assay Name), for the commercial assay product, kit, or platform used.
* Adds `Not Specified` as a permissible value for `specimen_type`.
* Identifier properties: standardizes the descriptions of record identifiers, and links `assay_record_id`, `cohort_record_id`, `immune_assay_record_id`, `sequencing_assay_record_id`, `tissue_imaging_assay_record_id`, and `consent_group_id` to caDSR CDE 14822135 (Data Record Link Unique Identifier). Accepted values are unchanged.
* Removes placeholder CDE entries from `dates_of_conduct` and `crdc_id`. Accepted values are unchanged.
* Updates CDE names in `Term:` entries to match their current caDSR names, and corrects the `tissue_category` description. Accepted values are unchanged.

# Data Model version 4.10.0
* `ctep_disease_term` now validates against CRDC EDP CRDC0010 version 2 (CTEP SDC v10 disease terms plus standard null values) instead of accepting free text. Values already loaded for CMB are being remapped to these terms before the next data load.
* Includes the 4.9.0 changes below, which were not released separately.

# Data Model version 4.9.0
* Renames the `cell_based_assay` node to `tissue_imaging_assay`, so that it records assays in the Tissue Imaging assay category (no assay data has been submitted to CTDC):
  * `cell_based_assay_record_id` to `tissue_imaging_assay_record_id`
  * `antibody_used_for_cell_based_assay` to `antibodies_used_for_tissue_imaging_assay`, which now accepts a list of antibody names (CDE 16964035 v1), since one stained tissue section uses several antibodies
* Updates the descriptions of `fluor_wavelength`, `roi_id`, and `positive_cell_detection` to refer to the tissue imaging assay. Their CDEs and accepted values are unchanged.

# Data Model version 4.8.0
* Aligns the sequencing properties on the `next_generation_sequencing_assay` node with the property names and caDSR CDEs used for sequencing data in the General Commons model.
* Renames five properties (no assay data has been submitted to CTDC):
  * `sequencing_platform` to `platform`, which now validates against CDE 6347771 v1
  * `paired_end_sequencing` to `library_layout`, which now validates against CDE 11527735 v2 (read layout values, replacing Yes/No)
  * `sequencing_read_length` to `read_length` (CDE 6380354 v1, integer)
  * `sequencing_depth` to `coverage`, now annotated with CDE 11556322 v2 (integer)
  * `total_reads` to `number_of_reads`, now annotated with CDE 11529035 v1 (integer)
* Adds six optional properties:
  * `instrument_model`: validates against CDE 6352164 v2
  * `library_strategy`: validates against CDE 6273393 v2
  * `library_selection`: validates against CDE 6347743 v2
  * `library_source_material`: validates against CDE 15235975 v1
  * `library_source_molecule`: validates against CDE 15235981 v1
  * `reference_genome_assembly`: annotated with CDE 11529031 v2; accepts GRCh37, GRCh37-lite, GRCh38, or Not specified in data
* Adds the standard caDSR null values (`useNullCDE`) to the eight properties above that have a value list.

# Data Model version 4.7.0
* Validates six assay properties against the permissible values of their caDSR CDEs. Each property previously accepted free text (`Type: string`) and now declares its caDSR CDE as its value source with an `Enum` reference:
  * `qc_status` (`assay`): CDE 16967966 v1
  * `library_preparation_kit` (`next_generation_sequencing_assay`): CDE 16964026 v1
  * `enrichment_kit` (`next_generation_sequencing_assay`): CDE 17006478 v1
  * `azimuth_reference` (`next_generation_sequencing_assay`): CDE 16967933 v1
  * `antigen_type` (`immune_assay`): CDE 17003293 v1
  * `positive_cell_detection` (`cell_based_assay`): CDE 16965685 v1
* Adds the standard caDSR null values (`useNullCDE`) to the same six properties.

# Data Model version 4.6.0
* Updates the caDSR CDE names recorded on 19 properties of the `assay`, `next_generation_sequencing_assay`, `immune_assay`, and `cell_based_assay` nodes to match their current caDSR long names. CDE codes and versions are unchanged, so the values these properties accept are unchanged.
* Removes the placeholder CDE bindings (`Code: 'TBD'`) from `immune_assay_record_id` and `cell_based_assay_record_id`.

# Data Model version 4.5.0
* Reverses the direction of the `of_assay` relationship so that `next_generation_sequencing_assay`, `immune_assay`, and `cell_based_assay` each point to their parent `assay` node, matching the child-to-parent direction used throughout the model.

# Data Model version 4.4.0
* Adds 'Alternative Treatment Decision' as a new permissible value for `off_treatment_reason`.
* Adds 'Alternative Treatment Decision' as a new permissible value for `off_study_reason`.
* Adds 'Ion AmpliSeq' as a new permissible value for `library_preparation_kit`.
* Adds NullCDE values to properties `primary_diagnosis_disease_group`, `snomed_disease_code` and `specimen_type`.

# Data Model version 4.3.0
* Disables CDE for `age_at_enrollment` and changes the definition to reflect this property is reported in years.
* Updates `age_at_enrollment` to only allow whole number values between 1 and 90.
* Adds new permissible values to property `primary_diagnosis_disease_group`.
* Updates the definition for property `primary_diagnosis_disease_group`.

# Data Model version 4.2.0
* Changes the permissible value 'NCI-MATCH' to 'MATCH' for `program_short_name`.
* Adds 'Comorbidity' as a new permissible value for `off_study_reason`.
* Adds 'Medical Aid in Dying' as a new permissible value for `primary_cause_of_death`.
* Adds 'Pathology Imaging' as a new permissible value for `data_file_type`.
* Adds five new permissible values for `ctep_disease_term`.

## Data Model version 4.1.1
* Updates `study_age_group` to enable multiple values that may be provided as a pipe-separated list.
* Updates `grant_or_affiliated_network` to enable multiple values that may be provided as a pipe-separated list.
* Updates CDE for `age_at_enrollment` to make reported value in days. 

## Data Model version 4.1.0
* Adds new permissible values to the Enum block for `specimen_type`.
* Updates definition for `assay_type`.

## Data Model version 4.0.0
* Changes requirements for property `primary_disease_site` to not required.
* Creates a new property `primary_disease_site_code`.
* **Breaking change** - Updates `primary_diagnosis_disease_group` from an optional to required property.
* **Breaking change** - Updates `specimen_category` from an optional to required property.
* Places `specimen_category` above `specimen_type` in the hierarchy of the data model 
* Updates `specimen_type` from a required to an optional property. 
* **Breaking change** - Updates CDE and renames property `icd_03_disease_term` to `icd_o_3_disease_term`.
* **Breaking change** - Updates CDE and renames property `icd_03_disease_code` to `icd_o_3_disease_code`.
* **Breaking change** - Updates CDE and renames property `icd_o_primary_site` to `icd_o_3_primary_site`.
* **Breaking change** - Disables the CDE for property `primary_diagnosis_disease_group` and adds Enum blocks for this property.

## Data Model version 3.10.0
* Disables the CDE for `data_file_type`.

## Data Model version 3.9.1
* Replaces syntax Req: Preferred with Req: 'No'.

## Data Model version 3.9.0
* Removes properties `azimuth_reference_genome_version` and `tabula_sapiens_reference_genome_version` from the next_generation_sequencing_assay node.
* Adds properties `tumor_figo_stage` and `tumor_r_iss_stage` to the diagnosis node.
* Updates CDE versions for the following properties: `study_age_group`, `image_type_included`, `sex`, `tumor_grade`, `tissue_category`, `data_file_format`.  These properties have their permissible values changed.

## Data Model version 3.8.0
* Updates the permissible values for `program_short_name`.
* Adds the property `specimen_preservation_method` to the specimen Node.

## Data Model version 3.7.0
* Disables CDEs for `occupation`, this property now accepts free text string values instead of a list of permissible values from the caDSR.
* Removes NullCDE from `radiological_procedure`.

### Data Model version 3.6.0
* Disables CDEs for `ncbi_taxonomy_id` and `ncbi_taxonomy_name` and adds Enum blocks for these properties.
* Disables CDEs for `anatomical_collection_site`, `primary_disease_site`, `radiological_procedure_anatomical_location`, `surgical_procedure_anatomical_location`, `specimen_type`, `therapy_name`, `icd_o_primary_site`, `icd_o_3_tissue_morphology`, `icd_10_disease_code`.  These CDEs do not specify permissible values within the caDSR and instead reference a URL or external source that administers controlled vocabularies and this is not directly resolvable within the current CRDC framework.

### Data Model version 3.5.0
* Disables CDEs for `program_name` and `program_short_name` and adds Enum blocks for these properties.
* Removes NullCDE from `program_name` and `program_short_name` as this is not compatible with Enum blocks.

### Data Model version 3.4.1
* Comments out model Enum blocks on 47 properties validated by a bound CDE, so the Data Model Navigator displays the authoritative permissible values from MDB. Restores the explicit Type declaration on each. No validation change.

### Data Model version 3.4.0
* Corrects CDE codes for `meddra_disease_code` and `ctep_disease_term`
* Disables CDE for `snomed_disease_code` to use model ENUMS instead
* Adds NullCDE for `primary_diagnosis_disease_group`, `radiological_procedure` and `anatomical_collection_site`

### Data Model version 3.3.0
* Changes property `assay_type` to `assay_category` and property `assay_subtype` to `assay_type`
* Updates CDE information for `paired_end_sequencing`, `sequencing_depth`, `total_reads`, and `target_capture_kit`
* Updates CDE information for `qc_status`, `primary_diagnosis_disease_group`, `snomed_disease_term`, `data_file_type` and `surgical_procedure_date`
* Updates CDE version number for multiple properties
* Adds a relationship between Study_Arm and Participant Nodes
* Adds NULL CDE values to `program_name`,  `program_short_name` and `radiation_extent`

### Data Model version 3.2.0
* Updates the relationship of_participant for participant-surgery, participant-therapy, and participant-radiotherapy.
* Adds 3 new properties to the therapy node: `current_response_to_therapy`, `date_of_current_response_to_therapy`, `date_of_best_response_to_therapy`

### Data Model version 3.1.0
* Adds 9 new properties to the therapy node: `off_treatment`, `off_treatment_reason`, `course_number`, `number_of_doses`, `planned_dose`, `planned_dose_units`, `dose_changes_delays`, `dose_changes_delays_description`, `therapy_description`
* Updates the relationship between Participant and Therapy to a 1:many

### Data Model version 3.0.0

* Removes the targeted_therapy and non_targeted_therapy nodes and replaced with a generic therapy node.  This new node contains a flag to indicate which type of therapy it corresponds to.
**Breaking change** — records previously submitted as Targeted_Therapy or Non_Targeted_Therapy will no longer validate against this version.
* Adds NullCDE flags to `specimen_type`, `specimen_category` and `tissue_category`.

### Data Model version 2.1.1

* Updates to the definitions to `ecog_ps` and `karnofsky`
* Adds CDE versions to `ecog_ps` and `karnofsky` that were previously missing
* Fixes property type for `karnofsky`, changed from percent to integer

### Data Model version 2.1.0

* Adds 4 new properties to the program node: `program_short_description`, `program_full_description`, `program_sort_order`, and `program_external_url`.  These properties were added to support a new Program and Program Details page within the CTDC application. 

### Data Model version 2.0.0

Release Date: 5/13/26

* Renames the `Radiology Images` enumerated value on the data\_file\_type property to `Radiology Imaging`. **Breaking change** — records previously submitted with `Radiology Images` will no longer validate against this version.
* Disables the CDE binding for the data\_file\_type property (caDSR Code 14824731, Electronic Data File Content Type) pending re-binding. The property and its enumerations remain in place; only the term mapping is suspended.

### Data Model version 1.23.0

* Added new properties to multiple nodes for the CIMAC-CIDC Network.
* Corrected property types for numeric values, setting integer to where decimals are not allowed
* Updated property units for numeric values that were missing to align with the property definition
* Populated missing property types

### Data Model version 1.22.2

* Updated relationships in the Assay node from one to one to many to one.

### Data Model version 1.22.1

* Removes unsupported enum blocks containing URLs
* Updates CDE for study\_biobank prop
* Disables unsupported CDE for primary\_diagnosis\_disease\_group
* Updates year\_of\_publication prop from type string to number

### Data Model version 1.22.0

Release Date: 1/20/26

* Adds Assay nodes for the CIMAC-CIDC Network.

### Data Model version 1.21.0

Release Date: 12/12/25

* Adds Study Arm and Cohort nodes.
* Introduces new properties and Common Data Elements for the CIMAC-CIDC Network.

### Data Model version 1.20.0

Release Date: 9/22/2025

* Enables Common Data Elements (CDEs) for the study\_type and data\_file\_type properties.

### Data Model version 1.19.0

Release Date: 9/15/2025

* Adds a property to store the study version.

### Data Model version 1.18.0

Release Date: 9/11/2025

* Updates enumerated values for the data\_file\_type property.

### Data Model version 1.17.0

Release Date: 9/11/2025

* Disables the CDE for the study\_type property and adds "Interventional" as an enumerated value.
* Updates the collection\_access property to type list.

### Data Model version 1.16.0

Release Date: 9/4/2025

* Adds enumerated value (Radiology Images) to the data\_file\_type property.

### Data Model version 1.15.0

Release Date: 8/21/2025

* Disables the CDE for the off\_study\_reason property

### Data Model version 1.14.0

Release Date: 8/21/2025

* Updates the ReadMe file
* Adds publication node and publication properties
* Adds many to many relationship between study and publication nodes
* Disables the CDE for the highest\_level\_of\_education property
* Enables the CDE for the date\_of\_diagnosis property and updates requirement to no
* Disables the CDE for the targeted\_therapy\_frequency property
* Disables the CDE for the non\_targeted\_therapy\_frequency property
* Disables the CDE for the best\_response\_to\_non\_targeted\_therapy property
* Disables the CDE for the survival\_status property
* Disables the CDE for the primary\_cause\_of\_death property and adds enumerated value
* Disables the CDE for the survival\_status property and updates the requirement to no

### Data Model version 1.13.0

Release Date 8/1/2025

* Adds temporary DMN config folder and files

### Data Model version 1.12.0

Release Date 7/31/2025

* Adds consent\_group node and properties
* Adds many to one relationship between consent\_group and study nodes
* Adds study\_accession property to the study node

### Data Model version 1.11.0

Release Date 7/29/2025

* Disables CDE for the snomed\_disease\_code property

### Data Model version 1.10.0

Release Date 7/29/2025

* Updates comment to indicate the data\_file node has been changed to file node

