import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "port/sata/phy-rtk-sata.c"


def extract_function(text, name):
    start = text.index(f"static int {name}(")
    opening = text.index("{", start)
    depth = 0
    for index in range(opening, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    raise AssertionError(f"unterminated function: {name}")


def build_harness():
    text = SOURCE.read_text(encoding="utf-8")
    definitions = text[text.index("#define RTK_SATA_PHY_NUMBER"):text.index("static int write_mdio_reg")]
    write_mdio = extract_function(text, "write_mdio_reg")
    init = extract_function(text, "phy_rtk_sata_init")
    return r'''
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define __iomem
#define BIT(n) (1U << (n))
#define CHIP_ID_RTD129X 0x1290
#define CHIP_ID_RTD1296 0x1296
#define CHIP_ID_RTD1319 0x1319
#define CHIP_ID_RTD1619 0x1619
#define RTD_CHIP_A00 0
#define RTD_CHIP_A01 1
#define RTD_CHIP_B00 2

struct device { struct device *parent; };
struct phy { struct device dev; };
struct reset_control;
struct clk;
enum rtd_chip_id { RTD_TEST_CHIP };
enum rtd_chip_revision { RTD_TEST_REVISION };

static unsigned int readl(void *address);
static void writel(unsigned int value, void *address);
static void udelay(unsigned int usec);
static void test_log(const char *format, ...);
static int reset_control_deassert(struct reset_control *rst);
static void *phy_get_drvdata(struct phy *phy);
static void *dev_get_drvdata(struct device *dev);

#define pr_err(...) test_log(__VA_ARGS__)
#define dev_info(dev, ...) test_log(__VA_ARGS__)
#define dev_err(dev, ...) test_log(__VA_ARGS__)
''' + definitions + write_mdio + init + r'''

#define MDIO_OFFSET 0x60
#define CTR1_OFFSET 0x64
#define SPD_OFFSET 0x68
#define SB2_OFFSET 1024
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))

static unsigned int mmio[512];
static unsigned int parameters[] = { 0x111, 0x222 };
static unsigned int txdrv[] = { 0x333, 0x444 };
static unsigned int rxsense[] = { 0x555, 0x666 };
static struct phy_rtk_desc desc;
static struct phy_rtk_priv priv;
static struct phy phy;
static struct device parent;
static char logs[16384];
static unsigned int write_values[64];
static unsigned int write_offsets[64];
static unsigned int writes_count;
static unsigned int mdio_successes;
static int fail_after;
static int in_failure;
static int failures;

static unsigned int readl(void *address)
{
    if (address == priv.base + MDIO_OFFSET) {
        if (in_failure)
            return 0x80;
        if ((int)mdio_successes == fail_after) {
            in_failure = 1;
            return 0x80;
        }
        return 0;
    }
    return *(unsigned int *)address;
}

static void writel(unsigned int value, void *address)
{
    write_values[writes_count] = value;
    write_offsets[writes_count] = (char *)address - (char *)priv.base;
    writes_count++;
    if (address == priv.base + MDIO_OFFSET)
        mdio_successes++;
    else
        *(unsigned int *)address = value;
}

static void udelay(unsigned int usec)
{
    (void)usec;
}

static void test_log(const char *format, ...)
{
    va_list args;
    size_t used = strlen(logs);

    va_start(args, format);
    vsnprintf(logs + used, sizeof(logs) - used, format, args);
    va_end(args);
}

static int reset_control_deassert(struct reset_control *rst)
{
    (void)rst;
    return 0;
}

static void *phy_get_drvdata(struct phy *phy_arg)
{
    (void)phy_arg;
    return &desc;
}

static void *dev_get_drvdata(struct device *dev)
{
    (void)dev;
    return &priv;
}

static void expect(int condition, const char *message)
{
    if (!condition) {
        fprintf(stderr, "FAIL: %s\nlogs:\n%s\n", message, logs);
        failures++;
    }
}

static void reset_run(int failure_after)
{
    memset(logs, 0, sizeof(logs));
    memset(write_values, 0, sizeof(write_values));
    memset(write_offsets, 0, sizeof(write_offsets));
    writes_count = 0;
    mdio_successes = 0;
    fail_after = failure_after;
    in_failure = 0;
}

static void expect_write(unsigned int index, unsigned int offset, unsigned int value)
{
    if (index >= writes_count || write_offsets[index] != offset || write_values[index] != value) {
        fprintf(stderr, "FAIL: write %u: got offset=0x%x value=0x%x, expected offset=0x%x value=0x%x\n",
                index, write_offsets[index], write_values[index], offset, value);
        failures++;
    }
}

static void expect_success(void)
{
    static const unsigned int expected[] = {
        0x111, 0x222, 0x333, 0x444, 0x555, 0x666,
        0x538E0411, 0x538E4411, 0x538E8411,
        0x7c002a11, 0x7c006a11, 0x7c00aa11,
    };
    unsigned int i;
    int ret = phy_rtk_sata_init(&phy);

    expect(ret == 0, "successful initialization returns zero");
    expect(writes_count == ARRAY_SIZE(expected) + 3, "successful initialization performs every write");
    expect(strstr(logs, "init phy1 OK") != NULL, "successful initialization reports OK");
    expect_write(0, SB2_OFFSET, BIT(1) | BIT(3) | BIT(5));
    expect_write(1, CTR1_OFFSET, 1);
    for (i = 0; i < ARRAY_SIZE(expected); i++)
        expect_write(i + 2, MDIO_OFFSET, expected[i]);
    expect_write(ARRAY_SIZE(expected) + 2, SPD_OFFSET, 0x5);
}

static void expect_failure(int success_before_failure)
{
    int ret;

    reset_run(success_before_failure);
    ret = phy_rtk_sata_init(&phy);
    expect(ret == -1, "MDIO timeout return value reaches the PHY caller");
    expect(mdio_successes == (unsigned int)success_before_failure, "initialization stops at the first timeout");
    expect(writes_count == (unsigned int)success_before_failure + 2, "timeout suppresses all later writes");
    expect(strstr(logs, "phy1 MDIO write failed: -1") != NULL, "timeout identifies PHY and error");
    expect(strstr(logs, "init phy1 OK") == NULL, "timeout cannot report init OK");

    reset_run(-1);
    expect_success();
}

int main(void)
{
    static const int failure_points[] = { 1, 3, 5, 7, 10 };
    unsigned int i;

    memset(mmio, 0, sizeof(mmio));
    memset(&desc, 0, sizeof(desc));
    memset(&priv, 0, sizeof(priv));
    memset(&phy, 0, sizeof(phy));
    priv.base = mmio;
    priv.sb2base = mmio + 256;
    priv.dev = &parent;
    priv.chip_id = CHIP_ID_RTD1296;
    priv.chip_revision = RTD_CHIP_B00;
    desc.index = 1;
    desc.param_size = ARRAY_SIZE(parameters);
    desc.param_table = parameters;
    desc.txdrv_size = ARRAY_SIZE(txdrv);
    desc.txdrv_table = txdrv;
    desc.rxsense_size = ARRAY_SIZE(rxsense);
    desc.rxsense_table = rxsense;
    desc.speed = 2;
    desc.phy = &phy;
    phy.dev.parent = &parent;

    reset_run(-1);
    expect_success();
    reset_run(-1);
    expect_success();
    for (i = 0; i < ARRAY_SIZE(failure_points); i++)
        expect_failure(failure_points[i]);

    if (failures)
        return EXIT_FAILURE;
    puts("sata_mdio_behavior: PASS");
    return EXIT_SUCCESS;
}
'''


class SATAMdioBehaviorTest(unittest.TestCase):
    def test_timeout_success_and_repeated_init(self):
        compiler = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc")
        if not compiler:
            self.skipTest("a host C compiler is required for the real C function harness")
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            harness = directory / "sata_mdio_harness.c"
            executable = directory / "sata_mdio_harness"
            harness.write_text(build_harness(), encoding="utf-8")
            compiled = subprocess.run(
                [compiler, "-std=gnu11", "-Wall", "-Wextra", str(harness), "-o", str(executable)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            result = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("sata_mdio_behavior: PASS", result.stdout)


class SATAMdioStructureTest(unittest.TestCase):
    def test_every_init_write_propagates_to_a_phy_specific_error(self):
        text = SOURCE.read_text(encoding="utf-8")
        init = extract_function(text, "phy_rtk_sata_init")
        checked = re.findall(
            r"ret = write_mdio_reg\([^;]+\);\s*if \(ret\)\s*goto mdio_fail;",
            init,
        )
        self.assertEqual(len(checked), 5)
        self.assertNotRegex(init, r"(?<!ret = )write_mdio_reg\(")
        self.assertIn('dev_err(priv->dev, "phy%d MDIO write failed: %d\\n", desc->index, ret);', init)
        self.assertLess(init.index('dev_info(priv->dev, "init phy%d OK'), init.index("mdio_fail:"))
        self.assertIn("return ret;", init.split("mdio_fail:", 1)[1])


if __name__ == "__main__":
    unittest.main()
