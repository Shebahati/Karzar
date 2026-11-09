export type HeroRevisionSummaryDto = {
  id: string;
  status: string;
  pack_sha256: string;
  created_at: string;
  created_by: number | null;
  publish_comment: string | null;
};

export type HeroRevisionListDto = {
  items: HeroRevisionSummaryDto[];
  total: number;
};

export type HeroValidationErrorDto = {
  field: string;
  message: string;
};

export type HeroValidateResponseDto = {
  valid: boolean;
  errors: HeroValidationErrorDto[];
};

export type HeroPublishResultDto = {
  revision_id: string;
  etag: string;
  published_at: string;
};

export type HeroPublishRequestDto = {
  expected_parent_revision_id: string | null;
  publish_comment?: string | null;
};

export type HeroRollbackRequestDto = {
  revision_id: string;
  expected_current_revision_id: string;
};
