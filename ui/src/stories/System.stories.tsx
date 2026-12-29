import type { Meta, StoryObj } from "@storybook/react-vite";
import { ApiError } from "../api/client";
import { CompareSkeleton, EngineOffline, ErrorDialog, ResultSkeleton } from "../components/system/SystemStates";

const meta: Meta = { title: "System states (G)" };
export default meta;
type S = StoryObj;

export const Offline: S = { render: () => <EngineOffline /> };
export const RequestFailed: S = {
  render: () => <ErrorDialog error={new ApiError(500, "internal", "The engine hit an unexpected error.", "a1b2c3d4e5f6", "POST /v1/analyze")} onRetry={() => {}} onClose={() => {}} />,
};
export const Loading: S = { render: () => <ResultSkeleton /> };
export const LoadingCompare: S = { render: () => <CompareSkeleton /> };
