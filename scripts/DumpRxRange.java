// DumpRxRange.java
// Generic Ghidra headless Java script to dump an arbitrary RX code range.
//
// Usage example:
//   analyzeHeadless.bat <projectDir> <projectName> \
//       -import <exe> -overwrite -noanalysis \
//       -ScriptPath "<workspace>\scripts" \
//       -postScript DumpRxRange.java 0042d3f4 0042d4cf <outputFile>
//
// @category EMU_RE

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.AddressIterator;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.symbol.RefType;
import ghidra.program.model.symbol.Reference;

import java.io.File;
import java.io.PrintWriter;
import java.util.ArrayList;
import java.util.List;

public class DumpRxRange extends GhidraScript {

    @Override
    public void run() throws Exception {
        if (getScriptArgs().length < 3) {
            printerr("Usage: DumpRxRange.java <startAddr> <endAddr> <outputFile>");
            return;
        }

        Address start = toAddr(getScriptArgs()[0]);
        Address end = toAddr(getScriptArgs()[1]);
        String outputFile = getScriptArgs()[2];

        File outFile = new File(outputFile);
        File parent = outFile.getParentFile();
        if (parent != null) {
            parent.mkdirs();
        }

        Listing listing = currentProgram.getListing();
        AddressSet range = new AddressSet(start, end);

        // Force local disassembly inside the requested range when running headless on a
        // temporary noanalysis import.
        AddressIterator addresses = range.getAddresses(true);
        while (addresses.hasNext() && !monitor.isCancelled()) {
            Address address = addresses.next();
            if (listing.getInstructionAt(address) == null) {
                disassemble(address);
            }
        }

        InstructionIterator instructions = listing.getInstructions(range, true);

        List<String> instructionLines = new ArrayList<>();
        List<String> callLines = new ArrayList<>();
        List<String> dataRefLines = new ArrayList<>();
        List<String> memoryWriteLines = new ArrayList<>();
        List<String> controlExitLines = new ArrayList<>();

        while (instructions.hasNext() && !monitor.isCancelled()) {
            Instruction instruction = instructions.next();
            instructionLines.add(formatInstruction(instruction));

            Reference[] refs = instruction.getReferencesFrom();
            for (Reference ref : refs) {
                RefType refType = ref.getReferenceType();
                Address toAddress = ref.getToAddress();
                String refLine = instruction.getAddress() + " -> " + toAddress + " [" + refType + "]";

                if (refType != null && refType.isCall()) {
                    callLines.add(refLine);
                } else if (refType != null && refType.isData()) {
                    dataRefLines.add(refLine);
                }

                if (toAddress.compareTo(start) < 0 || toAddress.compareTo(end) > 0) {
                    if (refType != null && (refType.isJump() || refType.isConditional() || refType.isTerminal())) {
                        controlExitLines.add(refLine);
                    }
                }
            }

            if (instruction.getNumOperands() > 0) {
                RefType destinationRefType = instruction.getOperandRefType(0);
                String destination = instruction.getDefaultOperandRepresentation(0);
                if (destinationRefType != null && destinationRefType.isWrite() && destination.contains("[")) {
                    StringBuilder writeLine = new StringBuilder();
                    writeLine.append(instruction.getAddress()).append(": ");
                    writeLine.append(destination);
                    if (instruction.getNumOperands() > 1) {
                        writeLine.append(" <- ").append(instruction.getDefaultOperandRepresentation(1));
                    }
                    writeLine.append(" [").append(instruction.getMnemonicString()).append("]");
                    memoryWriteLines.add(writeLine.toString());
                }
            }
        }

        try (PrintWriter out = new PrintWriter(outFile, "UTF-8")) {
            out.println("DumpRxRange — " + currentProgram.getName());
            out.println("Range: " + start + ".." + end);
            out.println();

            out.println("== Instructions ==");
            for (String line : instructionLines) {
                out.println(line);
            }
            out.println();

            out.println("== Calls ==");
            if (callLines.isEmpty()) {
                out.println("(none)");
            } else {
                for (String line : callLines) {
                    out.println(line);
                }
            }
            out.println();

            out.println("== Data References ==");
            if (dataRefLines.isEmpty()) {
                out.println("(none)");
            } else {
                for (String line : dataRefLines) {
                    out.println(line);
                }
            }
            out.println();

            out.println("== Memory Writes ==");
            if (memoryWriteLines.isEmpty()) {
                out.println("(none)");
            } else {
                for (String line : memoryWriteLines) {
                    out.println(line);
                }
            }
            out.println();

            out.println("== Control Exits ==");
            if (controlExitLines.isEmpty()) {
                out.println("(none)");
            } else {
                for (String line : controlExitLines) {
                    out.println(line);
                }
            }
        }

        println("Wrote range dump to: " + outFile.getAbsolutePath());
    }

    private String formatInstruction(Instruction instruction) {
        StringBuilder line = new StringBuilder();
        line.append(instruction.getAddress()).append(": ");
        line.append(instruction.getMnemonicString());
        if (instruction.getNumOperands() > 0) {
            line.append(" ");
        }
        for (int index = 0; index < instruction.getNumOperands(); index++) {
            if (index > 0) {
                line.append(", ");
            }
            line.append(instruction.getDefaultOperandRepresentation(index));
        }
        return line.toString();
    }
}