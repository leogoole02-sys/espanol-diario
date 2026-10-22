CREATE TABLE `ai_usage` (
	`key` text PRIMARY KEY NOT NULL,
	`count` integer DEFAULT 0 NOT NULL
);
--> statement-breakpoint
CREATE TABLE `study_attempts` (
	`id` text PRIMARY KEY NOT NULL,
	`owner` text NOT NULL,
	`question_id` text NOT NULL,
	`session_id` text NOT NULL,
	`answer` text NOT NULL,
	`status` text NOT NULL,
	`hinted` integer DEFAULT false NOT NULL,
	`created_at` text NOT NULL,
	`feedback` text NOT NULL
);
--> statement-breakpoint
CREATE INDEX `attempts_owner_time` ON `study_attempts` (`owner`,`created_at`);