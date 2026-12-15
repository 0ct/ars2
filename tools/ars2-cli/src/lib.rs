pub mod cli;
pub mod doctor;
pub mod error;
pub mod model;
pub mod monitor;
pub mod release;
pub mod report;
pub mod ssh;
pub mod trends;

pub use error::{Error, Result};

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Outcome {
    Pass,
    Fail,
    Incomplete,
}

impl Outcome {
    pub fn exit_code(self) -> u8 {
        match self {
            Self::Pass => 0,
            Self::Fail => 1,
            Self::Incomplete => 3,
        }
    }
}
