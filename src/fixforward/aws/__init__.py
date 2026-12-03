"""AWS service wrappers for Amazon S3 and Amazon DynamoDB."""

from fixforward.aws.dynamodb_service import DynamoDBIssueRepository
from fixforward.aws.s3_service import S3ImageService

__all__ = ["DynamoDBIssueRepository", "S3ImageService"]

