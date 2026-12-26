import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.util.Arrays;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Runs one DaCapo avrora iteration as org.dacapo.harness.Avrora does, but with avrora on the application class path (the
 * harness loads it through DacapoClassLoader, which archives do not serve).
 *
 * usage: AvroraDirect SCRATCH ARGS...   (ARGS are a size's arguments in DaCapo's META-INF/cnf/avrora.cnf)
 */
public final class AvroraDirect {
  private static final long CYCLES = 30L * 7_372_800;  // 30 simulated seconds of a mica2's clock

  public static void main(String[] a) throws Exception {
    // As in the harness: avrora must not find a ~/.avrora.
    System.setProperty("user.home", a[0] + "/avrora");
    PrintStream stdout = System.out, stderr = System.err;
    ByteArrayOutputStream out = new ByteArrayOutputStream(), err = new ByteArrayOutputStream();
    System.setOut(new PrintStream(out, true));
    System.setErr(new PrintStream(err, true));
    long start = System.nanoTime();
    avrora.Main.main(Arrays.copyOfRange(a, 1, a.length));
    long ms = (System.nanoTime() - start) / 1_000_000;
    System.setOut(stdout);
    System.setErr(stderr);
    System.err.println("iteration_ms=" + ms);

    // The order of the events differs between runs; the simulated time and the nodes do not.
    String text = out.toString().replaceAll("\u001b\\[[0-9;]*m", "");
    Matcher m = Pattern.compile("Simulated time: (\\d+) cycles").matcher(text);
    long cycles = m.find() ? Long.parseLong(m.group(1)) : -1;
    long nodes = text.lines().filter(l -> l.matches("\\s*\\d+\\s+\\d+ / \\d+\\s+\\d+ / \\d+\\s+\\d+\\s*")).count();
    System.out.println("simulated " + cycles + " cycles, " + nodes + " nodes");
    // DaCapo's own check: nothing on stderr.
    if (cycles != CYCLES || nodes == 0 || err.size() != 0) {
      System.err.println("wrong result\n" + err);
      System.exit(1);
    }
  }
}
