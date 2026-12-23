// The part of Bengaluru whose roads we know. A test checks that it is the same box as in services/environment/config.py.
import type { Position } from "./api";

export const WEST = 77.54, SOUTH = 13.02, EAST = 77.66, NORTH = 13.15;
export const inOurArea = ({ lat, lon }: Position) => lat > SOUTH && lat < NORTH && lon > WEST && lon < EAST;
