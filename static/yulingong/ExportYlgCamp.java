import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Instruction;
public class ExportYlgCamp extends ghidra.app.script.GhidraScript {
  public void run() throws Exception {
    println("PROGRAM "+currentProgram.getName()+" BASE "+currentProgram.getImageBase());
    for(long[] range : new long[][]{{0x0390d640L,0x0390da40L},{0x03b8a000L,0x03b8a1d0L}}) {
      println("RANGE "+Long.toHexString(range[0])+".."+Long.toHexString(range[1]));
      Address a=toAddr(range[0]);
      disassemble(a);
      Instruction i=currentProgram.getListing().getInstructionAt(a);
      while(i!=null && i.getAddress().getOffset()<range[1]) {
        println(i.getAddress()+" "+i.toString());
        i=currentProgram.getListing().getInstructionAfter(i.getAddress());
      }
    }
  }
}