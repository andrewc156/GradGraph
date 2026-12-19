"""Load the installed OR-Tools wire definitions using Pyodide's protobuf runtime."""

from pathlib import Path

from google.protobuf.descriptor_pb2 import FileDescriptorProto
from google.protobuf.message_factory import GetMessages

messages = GetMessages(
    [
        FileDescriptorProto.FromString(Path(__file__).with_name(name + ".proto").read_bytes())
        for name in ("cp_model", "sat_parameters")
    ]
)
CpModelProto = messages["operations_research.sat.CpModelProto"]
CpSolverResponse = messages["operations_research.sat.CpSolverResponse"]
SatParameters = messages["operations_research.sat.SatParameters"]
