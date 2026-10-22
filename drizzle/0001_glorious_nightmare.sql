CREATE TABLE `study_checkins` (
	`key` text PRIMARY KEY NOT NULL,
	`owner` text NOT NULL,
	`day` text NOT NULL,
	`created_at` text NOT NULL
);
--> statement-breakpoint
CREATE INDEX `checkins_owner_day` ON `study_checkins` (`owner`,`day`);--> statement-breakpoint
ALTER TABLE `study_attempts` ADD `received_at` text;--> statement-breakpoint
ALTER TABLE `study_attempts` ADD `goal_eligible` integer DEFAULT false NOT NULL;--> statement-breakpoint
ALTER TABLE `study_attempts` ADD `mode` text;