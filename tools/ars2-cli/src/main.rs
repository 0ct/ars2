use std::process::ExitCode;

use ars2_cli::cli::{Cli, Commands};
use ars2_cli::{doctor, monitor, release, report, trends};
use clap::Parser;

fn main() -> ExitCode {
    let cli = Cli::parse();
    let result = match cli.command {
        Commands::Doctor(args) => doctor::run(&args),
        Commands::Monitor(args) => monitor::run(&args),
        Commands::Report(args) => report::run(&args),
        Commands::Trends(args) => trends::run(&args),
        Commands::VerifyRelease(args) => release::run(&args),
    };

    match result {
        Ok(outcome) => ExitCode::from(outcome.exit_code()),
        Err(error) => {
            eprintln!("ERROR: {error}");
            ExitCode::from(error.exit_code())
        }
    }
}
