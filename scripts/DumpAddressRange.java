// DumpAddressRange.java
// Generic Ghidra headless Java script to dump an arbitrary instruction range.
//
// Usage:
//   analyzeHeadless.bat <projectRoot> <projectName> \
//       -process "eManagerII.exe" -noanalysis \
//       -scriptPath "<workspace>\scripts" \
//       -postScript DumpAddressRange.java 0042d3d0 0042d7c0 0042d3d0_0042d7c0.txt
//
// @category EMU_RE

import ghidra.app.script.GhidraScript;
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

public class DumpAddressRange extends GhidraScript {

    private static final String OUTPUT_DIR = "C:\\path\\to\\emanage-ultimate-reborn\\ghidra_exports\\live_ranges";

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 3) {
            throw new IllegalArgumentException("Expected args: <start> <end> <outputFileName>");
        }

        Address start = toAddr(args[0]);
        Address end = toAddr(args[1]);
        String outputFileName = args[2];

        new File(OUTPUT_DIR).mkdirs();
        String outputPath = OUTPUT_DIR + "\\" + outputFileName;

        Listing listing = currentProgram.getListing();
        AddressSet range = new AddressSet(start, end);
        InstructionIterator instructions = listing.getInstructions(range, true);

        List<String> instructionLines = new ArrayList<>();
        List<String> callLines = new ArrayList<>();
        List<String> dataRefLines = new ArrayList<>();
        List<String> memoryWriteLines = new ArrayList<>();
        List<String> controlExitLines = new ArrayList<>();

        while (instructions.hasNext() && !monitor.isCancelled()) {
            Instruction instruction = instructions.next();
            if (instruction.getAddress().compareTo(end) > 0) {
                break;
            }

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

                if (refType != null && (refType.isJump() || refType.isConditional() || refType.isTerminal())) {
                    if (toAddress.compareTo(start) < 0 || toAddress.compareTo(end) > 0) {
                        controlExitLines.add(refLine);
                    }
                }
            }

            for (int operandIndex = 0; operandIndex < instruction.getNumOperands(); operandIndex++) {
                RefType operandRefType = instruction.getOperandRefType(operandIndex);
                String operandText = instruction.getDefaultOperandRepresentation(operandIndex);
                if (operandRefType != null && operandRefType.isWrite() && operandText.contains("[")) {
                    StringBuilder writeLine = new StringBuilder();
                    writeLine.append(instruction.getAddress()).append(": ");
                    writeLine.append(operandText);
                    if (instruction.getNumOperands() > operandIndex + 1) {
                        writeLine.append(" <- ").append(instruction.getDefaultOperandRepresentation(operandIndex + 1));
                    }
                    writeLine.append(" [").append(instruction.getMnemonicString()).append("]");
                    memoryWriteLines.add(writeLine.toString());
                    break;
                }
            }
        }

        try (PrintWriter out = new PrintWriter(outputPath, "UTF-8")) {
            out.println("DumpAddressRange — " + currentProgram.getName());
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

        println("Wrote live range dump to: " + outputPath);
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