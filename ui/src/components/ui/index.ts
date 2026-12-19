/**
 * The console's component kit (FR-UI-66, rebuild plan B.4). Every screen builds from these;
 * none imports a vendor primitive directly, and every value comes from a token.
 *
 * Message tiers (FR-UI-14): an action's outcome is a toast (`useToast`, raised by
 * `useOutcome().report`); a persistent condition is a `Banner` at the top of the content;
 * a field's issue is inline (`InlineMessage`). Loading is a `Skeleton`; nothing-yet is an
 * `EmptyState`.
 */

export { Button, IconButton, SplitButton, buttonClass, type ButtonSize, type ButtonVariant } from "./Button";
export { Menu, type MenuItem } from "./Menu";
export { Dialog, Drawer, useModal, restoreFocus, type DialogVariant } from "./Dialog";
export {
  PageHeader,
  Card,
  Section,
  KeyValueList,
  StatTile,
  EmptyState,
  Avatar,
  Disclosure,
  Tooltip,
  InfoTip,
} from "./Layout";
export {
  DataTable,
  ProgressBar,
  ProgressRing,
  SegmentedProgress,
  StatusPill,
  Timeline,
  VoteDots,
  RubricMatrix,
  type Column,
  type Segment,
  type Tone,
  type TimelineEvent,
  type RubricRow,
  type RubricLevel,
} from "./Data";
export { FileDropzone, ChoiceCards, Tabs, SegmentedControl, fileSize, type Choice, type TabSpec, type DroppedFile } from "./Inputs";
export { MoneyText, DateText, Plural, Highlighted, QuoteText, formatMoney, formatDate, plural, plainMoney } from "./format";
export {
  ConfidenceMeter,
  ConfidenceText,
  ConfidenceSwatch,
  confidencePercent,
  confidenceWord,
  confidenceBasisSentence,
  type ConfidenceBand,
} from "./Confidence";
export { Banner, InlineNote as InlineMessage, Skeleton, useToast, type Toast } from "../../state/StateDisplay";
export { Field } from "../Field";
