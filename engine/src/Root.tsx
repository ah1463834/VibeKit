import React from "react";
import { Composition, type CalculateMetadataFunction } from "remotion";
import { defaultVibeProps, VibeVideo, type VibeProps } from "./VibeVideo";

const calculateMetadata: CalculateMetadataFunction<VibeProps> = ({ props }) => ({
  durationInFrames: props.durationInFrames || defaultVibeProps.durationInFrames,
  fps: props.fps || defaultVibeProps.fps,
  width: props.width || defaultVibeProps.width,
  height: props.height || defaultVibeProps.height,
});

export const RemotionRoot: React.FC = () => (
  <Composition
    id="VibeVideo"
    component={VibeVideo}
    durationInFrames={defaultVibeProps.durationInFrames}
    fps={defaultVibeProps.fps}
    width={defaultVibeProps.width}
    height={defaultVibeProps.height}
    defaultProps={defaultVibeProps}
    calculateMetadata={calculateMetadata}
  />
);
