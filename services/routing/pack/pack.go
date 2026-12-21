// Package pack reads the simple binary files that services/environment/pack.py writes.
package pack

import (
	"encoding/binary"
	"encoding/json"
	"fmt"
	"math"
)

const (
	Map   = "SAAFMAP1"
	Costs = "SAAFCST1"
)

type File struct {
	Header []byte // the JSON header, so each caller can read its own facts
	ints   map[string][]int32
	floats map[string][]float32
	bytes  map[string][]uint8
}

// Read checks the kind and every length, so a cut-off file gives an error and never a crash.
func Read(kind string, data []byte) (*File, error) {
	if len(data) < 12 || string(data[:8]) != kind {
		return nil, fmt.Errorf("not a %s file", kind)
	}
	size := uint64(binary.LittleEndian.Uint32(data[8:12]))
	if size > uint64(len(data)-12) {
		return nil, fmt.Errorf("%s file is cut off in the header", kind)
	}
	f := &File{Header: data[12 : 12+size], ints: map[string][]int32{}, floats: map[string][]float32{}, bytes: map[string][]uint8{}}
	var header struct {
		Arrays []struct {
			Name, Type string
			Length     int
		}
	}
	if err := json.Unmarshal(f.Header, &header); err != nil {
		return nil, fmt.Errorf("%s header: %w", kind, err)
	}
	rest := data[12+size:]
	for _, a := range header.Arrays {
		width := 4
		if a.Type == "u1" {
			width = 1
		}
		if a.Length < 0 || a.Length > len(rest)/width {
			return nil, fmt.Errorf("%s file is cut off in %q", kind, a.Name)
		}
		part := rest[:a.Length*width]
		rest = rest[a.Length*width:]
		switch a.Type {
		case "u1":
			f.bytes[a.Name] = append([]uint8(nil), part...)
		case "i4":
			out := make([]int32, a.Length)
			for i := range out {
				out[i] = int32(binary.LittleEndian.Uint32(part[i*4:]))
			}
			f.ints[a.Name] = out
		case "f4":
			out := make([]float32, a.Length)
			for i := range out {
				out[i] = math.Float32frombits(binary.LittleEndian.Uint32(part[i*4:]))
			}
			f.floats[a.Name] = out
		default:
			return nil, fmt.Errorf("%q has unknown type %q", a.Name, a.Type)
		}
	}
	return f, nil
}

func (f *File) Ints(name string) []int32     { return f.ints[name] }
func (f *File) Floats(name string) []float32 { return f.floats[name] }
func (f *File) Bytes(name string) []uint8    { return f.bytes[name] }
