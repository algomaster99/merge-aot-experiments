import org.dacapo.harness.LatencyReporter;

/**
 * Runs one DaCapo jme iteration as org.dacapo.harness.JME does, but with jMonkeyEngine on the application class path
 * (the harness loads it through DacapoClassLoader, which archives do not serve). DaCapo's patch renders headless.
 *
 * usage: JmeDirect TEST FRAMES   (one size's arguments from DaCapo's META-INF/cnf/jme.cnf)
 */
public final class JmeDirect {
  public static void main(String[] a) throws Exception {
    LatencyReporter.initialize(Integer.parseInt(a[1]), 1);
    System.setProperty("framesToRender", a[1]);
    long start = System.nanoTime();
    jme3test.TestChooser.main(new String[] {a[0]});
    System.err.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);
    // The harness exits after the last iteration too, without waiting for the engine's threads.
    System.exit(0);
  }
}
