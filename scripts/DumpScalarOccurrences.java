import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.io.PrintWriter;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.listing.Data;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.scalar.Scalar;
import ghidra.program.model.symbol.Reference;

public class DumpScalarOccurrences extends GhidraScript {

    @Override
    protected void run() throws Exception {
        if (getScriptArgs().length < 2) {
            printerr("Usage: DumpScalarOccurrences.java <hexValue> <outputFile>");
            return;
        }

        long target = Long.decode(getScriptArgs()[0]);
        File outputFile = new File(getScriptArgs()[1]);
        outputFile.getParentFile().mkdirs();

        try (PrintWriter out = new PrintWriter(new FileWriter(outputFile))) {
            out.printf("Target scalar: 0x%X%n%n", target);
            dumpInstructionOccurrences(out, target);
            out.println();
            dumpDataOccurrences(out, target);
            out.println();
            dumpRawMemoryOccurrences(out, target);
        }
    }

    private void dumpInstructionOccurrences(PrintWriter out, long target) {
        out.println("== Instruction Scalar Occurrences ==");
        Listing listing = currentProgram.getListing();
        boolean found = false;
        for (Instruction instruction : listing.getInstructions(true)) {
            int operandCount = instruction.getNumOperands();
            for (int operandIndex = 0; operandIndex < operandCount; operandIndex++) {
                for (Object operandObject : instruction.getOpObjects(operandIndex)) {
                    if (operandObject instanceof Scalar) {
                        Scalar scalar = (Scalar) operandObject;
                        long value = scalar.getUnsignedValue();
                        if (value == target) {
                            found = true;
                            out.printf("%s: %s%n", instruction.getAddress(), instruction);
                        }
                    }
                }
            }
        }
        if (!found) {
            out.println("(none)");
        }
    }

    private void dumpDataOccurrences(PrintWriter out, long target) {
        out.println("== Defined Data Scalar Occurrences ==");
        Listing listing = currentProgram.getListing();
        boolean found = false;
        for (Data data : listing.getDefinedData(true)) {
            Object valueObject = data.getValue();
            if (valueObject instanceof Scalar) {
                Scalar scalar = (Scalar) valueObject;
                long value = scalar.getUnsignedValue();
                if (value == target) {
                    found = true;
                    out.printf("%s: %s = 0x%X%n", data.getAddress(), data.getDataType().getName(), value);
                    dumpNearbyDwords(out, data.getAddress(), 6);
                    dumpRefsTo(out, data.getAddress());
                }
            }
        }
        if (!found) {
            out.println("(none)");
        }
    }

    private void dumpRawMemoryOccurrences(PrintWriter out, long target) throws IOException {
        out.println("== Raw Little-Endian Dword Occurrences ==");
        Memory memory = currentProgram.getMemory();
        byte[] needle = new byte[] {
                (byte) (target & 0xff),
                (byte) ((target >> 8) & 0xff),
                (byte) ((target >> 16) & 0xff),
                (byte) ((target >> 24) & 0xff)
        };
        AddressSet initialized = new AddressSet(memory.getLoadedAndInitializedAddressSet());
        Address current = initialized.getMinAddress();
        boolean found = false;
        while (current != null && initialized.contains(current)) {
            Address foundAddress = memory.findBytes(current, initialized.getMaxAddress(), needle, null, true,
                    getMonitor());
            if (foundAddress == null) {
                break;
            }
            found = true;
            out.printf("%s%n", foundAddress);
            dumpNearbyDwords(out, foundAddress, 6);
            dumpRefsTo(out, foundAddress);
            current = foundAddress.add(1);
        }
        if (!found) {
            out.println("(none)");
        }
    }

    private void dumpNearbyDwords(PrintWriter out, Address address, int count) {
        out.println("  Nearby dwords:");
        for (int index = 0; index < count; index++) {
            Address cursor = address.add(index * 4L);
            try {
                int value = getInt(cursor);
                out.printf("    %s : 0x%08X%n", cursor, value);
            } catch (Exception ex) {
                out.printf("    %s : <unreadable>%n", cursor);
            }
        }
    }

    private void dumpRefsTo(PrintWriter out, Address address) {
        out.println("  Refs to:");
        Reference[] references = getReferencesTo(address);
        boolean found = false;
        for (Reference reference : references) {
            found = true;
            out.printf("    %s -> %s%n", reference.getFromAddress(), reference.getReferenceType());
        }
        if (!found) {
            out.println("    (none)");
        }
    }
}